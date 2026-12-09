"""Migrations, constraints and row-level security against a real Postgres.

Each test applies all migrations to a fresh schema inside a transaction that is always
rolled back, so the target database is left unchanged. Set PREPWISE_TEST_DATABASE_URL to run
(CI uses a Postgres service container); otherwise these tests are skipped.
"""

import datetime as dt
import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import psycopg
import pytest
from psycopg import errors, sql

from prepwise import db
from prepwise.costs import money_lost

pytestmark = pytest.mark.db

TOKEN_A, TOKEN_B = "token-a-" + "x" * 20, "token-b-" + "y" * 20


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    url = os.environ.get("PREPWISE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("PREPWISE_TEST_DATABASE_URL not set")
    with (
        psycopg.connect(url, prepare_threshold=None) as connection,
        connection.transaction(force_rollback=True),
    ):
        schema = f"test_{uuid.uuid4().hex[:10]}"
        connection.execute(sql.SQL("create schema {}").format(sql.Identifier(schema)))
        connection.execute("select set_config('search_path', %s, true)", (schema,))
        db.migrate(connection, db.load_migrations())
        yield connection


def insert_business(conn: psycopg.Connection, code: str, token: str) -> uuid.UUID:
    row = conn.execute(
        """insert into businesses (code, type, city, open_time, close_time, owner_link_token_hash,
                                   status)
           values (%s, 'bakery', 'Pune', '08:00', '20:00', %s, 'pilot') returning id""",
        (code, db.hash_token(token)),
    ).fetchone()
    assert row is not None
    return row[0]


def insert_item(conn: psycopg.Connection, business_id: uuid.UUID, name: str) -> uuid.UUID:
    row = conn.execute(
        """insert into items (business_id, name, unit_price, unit_cost, salvage_value, batch_size)
           values (%s, %s, 20, 8, 2, 6) returning id""",
        (business_id, name),
    ).fetchone()
    assert row is not None
    return row[0]


def insert_log(
    conn: psycopg.Connection,
    business_id: uuid.UUID,
    item_id: uuid.UUID,
    day: dt.date,
    made: int,
    leftover: int,
    sold_out_at: str | None = None,
) -> None:
    conn.execute(
        """insert into daily_logs (business_id, item_id, log_date, made_qty, leftover_qty,
                                   sold_out_at, source, is_synthetic)
           values (%s, %s, %s, %s, %s, %s, 'sheet', false)""",
        (business_id, item_id, day, made, leftover, sold_out_at),
    )


@pytest.fixture
def two_businesses(conn: psycopg.Connection) -> dict[str, uuid.UUID]:
    a = insert_business(conn, "P1-bakery-pune", TOKEN_A)
    b = insert_business(conn, "P2-cafe-pune", TOKEN_B)
    item_a, item_b = insert_item(conn, a, "Pav"), insert_item(conn, b, "Croissant")
    day = dt.date(2026, 12, 1)
    insert_log(conn, a, item_a, day, 48, 3)
    insert_log(conn, b, item_b, day, 30, 0, "14:00")
    for item in (item_a, item_b):
        for arm, target in (("treatment", day), ("control", day + dt.timedelta(days=1))):
            conn.execute(
                """insert into recommendations (item_id, target_date, arm, recommended_qty,
                                                critical_ratio, reason_text)
                   values (%s, %s, %s, 42, 0.667, 'usual')""",
                (item, target, arm),
            )
    conn.execute("insert into pipeline_runs (status) values ('success')")
    conn.execute("insert into checkins (business_id, date, notes) values (%s, %s, 'n')", (a, day))
    return {"a": a, "b": b, "item_a": item_a, "item_b": item_b}


def count(conn: psycopg.Connection, table: str) -> int:
    row = conn.execute(sql.SQL("select count(*) from {}").format(sql.Identifier(table))).fetchone()
    assert row is not None
    return int(row[0])


# --- migrations -------------------------------------------------------------------------


def test_migrations_are_idempotent(conn: psycopg.Connection) -> None:
    migrations = db.load_migrations()
    assert db.pending(conn, migrations) == []
    assert db.migrate(conn, migrations) == []


def test_edited_migration_is_refused(conn: psycopg.Connection) -> None:
    edited = [db.Migration(m.version, m.name, m.sql + "\n-- edit") for m in db.load_migrations()]
    with pytest.raises(db.MigrationError, match="changed after it was applied"):
        db.pending(conn, edited)


def test_removed_migration_is_refused(conn: psycopg.Connection) -> None:
    with pytest.raises(db.MigrationError, match="missing on disk"):
        db.pending(conn, db.load_migrations()[:1])


def test_every_table_has_rls(conn: psycopg.Connection) -> None:
    rows = conn.execute(
        """select c.relname from pg_class c
           where c.relnamespace = current_schema()::regnamespace and c.relkind = 'r'
             and not c.relrowsecurity"""
    ).fetchall()
    assert rows == []


def test_supabase_api_roles_have_no_table_access(conn: psycopg.Connection) -> None:
    roles = [
        r[0]
        for r in conn.execute(
            "select rolname from pg_roles where rolname in ('anon', 'authenticated')"
        ).fetchall()
    ]
    if not roles:
        pytest.skip("not a Supabase database")
    rows = conn.execute(
        """select r.rolname, c.relname from pg_class c cross join unnest(%s::text[]) as r(rolname)
           where c.relnamespace = current_schema()::regnamespace and c.relkind in ('r', 'v')
             and has_table_privilege(r.rolname, c.oid, 'select, insert, update, delete')""",
        (roles,),
    ).fetchall()
    assert rows == []


# --- constraints ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("price", "cost", "salvage"), [(20, 20, 0), (20, 25, 0), (20, 8, 9), (20, 8, -1)]
)
def test_item_economics_are_enforced(
    conn: psycopg.Connection, price: float, cost: float, salvage: float
) -> None:
    business = insert_business(conn, "P9-bakery-pune", "t" * 24)
    with pytest.raises(errors.CheckViolation), conn.transaction():
        conn.execute(
            """insert into items (business_id, name, unit_price, unit_cost, salvage_value)
               values (%s, 'x', %s, %s, %s)""",
            (business, price, cost, salvage),
        )


def test_log_rules(conn: psycopg.Connection, two_businesses: dict[str, uuid.UUID]) -> None:
    a, item_a, item_b = two_businesses["a"], two_businesses["item_a"], two_businesses["item_b"]
    day = dt.date(2026, 12, 2)
    with pytest.raises(errors.CheckViolation), conn.transaction():
        insert_log(conn, a, item_a, day, made=10, leftover=11)
    with pytest.raises(errors.CheckViolation), conn.transaction():
        insert_log(conn, a, item_a, day, made=10, leftover=2, sold_out_at="13:00")
    with pytest.raises(errors.ForeignKeyViolation), conn.transaction():
        insert_log(conn, a, item_b, day, made=10, leftover=0)  # item of another business
    with pytest.raises(errors.UniqueViolation), conn.transaction():
        insert_log(conn, a, item_a, dt.date(2026, 12, 1), made=1, leftover=0)
    row = conn.execute(
        "select sold_qty from daily_logs where item_id = %s and log_date = '2026-12-01'", (item_a,)
    ).fetchone()
    assert row == (45,)


def test_pipeline_run_lock(conn: psycopg.Connection) -> None:
    conn.execute("insert into pipeline_runs default values")
    with pytest.raises(errors.UniqueViolation), conn.transaction():
        conn.execute("insert into pipeline_runs default values")


def test_started_experiment_days_are_locked(conn: psycopg.Connection) -> None:
    business = insert_business(conn, "P3-bakery-pune", "u" * 24)
    today = conn.execute("select (now() at time zone 'Asia/Kolkata')::date").fetchone()
    assert today is not None
    past, future = today[0], today[0] + dt.timedelta(days=3)
    for day in (past, future):
        conn.execute(
            "insert into experiment_assignments (business_id, date, arm, block_id)"
            " values (%s, %s, 'control', 1)",
            (business, day),
        )
    with pytest.raises(errors.CheckViolation, match="locked"), conn.transaction():
        conn.execute("update experiment_assignments set arm = 'treatment' where date = %s", (past,))
    with pytest.raises(errors.CheckViolation), conn.transaction():
        conn.execute("delete from experiment_assignments where date = %s", (past,))
    conn.execute("update experiment_assignments set arm = 'treatment' where date = %s", (future,))


# --- row-level security (NFR-4: zero cross-business leaks) ------------------------------


def test_owner_sees_only_own_business(
    conn: psycopg.Connection, two_businesses: dict[str, uuid.UUID]
) -> None:
    with conn.transaction():
        db.as_owner(conn, TOKEN_A)
        ids = {r[0] for r in conn.execute("select id from businesses").fetchall()}
        assert ids == {two_businesses["a"]}
        for table in ("items", "daily_logs", "core_item_day"):
            rows = conn.execute(
                sql.SQL("select business_id from {}").format(sql.Identifier(table))
            ).fetchall()
            assert {r[0] for r in rows} == {two_businesses["a"]}, table
        conn.execute("reset role")


@pytest.mark.parametrize("token", ["", "wrong-token-zzzzzzzzzzzz", TOKEN_A.upper()])
def test_bad_token_sees_nothing(
    conn: psycopg.Connection, two_businesses: dict[str, uuid.UUID], token: str
) -> None:
    with conn.transaction():
        db.as_owner(conn, token)
        for table in ("businesses", "items", "daily_logs", "recommendations", "core_item_day"):
            assert count(conn, table) == 0, table
        conn.execute("reset role")


@pytest.mark.parametrize("table", ["pipeline_runs", "checkins", "schema_migrations"])
def test_owner_cannot_read_operator_tables(
    conn: psycopg.Connection, two_businesses: dict[str, uuid.UUID], table: str
) -> None:
    with pytest.raises(errors.InsufficientPrivilege), conn.transaction():
        db.as_owner(conn, TOKEN_A)
        count(conn, table)


def test_owner_writes_only_for_own_business(
    conn: psycopg.Connection, two_businesses: dict[str, uuid.UUID]
) -> None:
    with conn.transaction():
        db.as_owner(conn, TOKEN_A)
        conn.execute(
            "insert into feedback (business_id, rating) values (%s, 5)", (two_businesses["a"],)
        )
        conn.execute(
            "insert into overrides (item_id, target_date, actual_prep_qty, reason)"
            " values (%s, '2026-12-02', 50, 'order')",
            (two_businesses["item_a"],),
        )
        conn.execute("reset role")
    for statement, value in (
        ("insert into feedback (business_id, rating) values (%s, 1)", two_businesses["b"]),
        (
            "insert into overrides (item_id, target_date, actual_prep_qty, reason)"
            " values (%s, '2026-12-02', 1, 'other')",
            two_businesses["item_b"],
        ),
    ):
        with pytest.raises(errors.InsufficientPrivilege), conn.transaction():
            db.as_owner(conn, TOKEN_A)
            conn.execute(statement, (value,))
    with pytest.raises(errors.InsufficientPrivilege), conn.transaction():
        db.as_owner(conn, TOKEN_A)
        conn.execute("update items set unit_price = 1")


def test_control_day_recommendations_are_hidden(
    conn: psycopg.Connection, two_businesses: dict[str, uuid.UUID]
) -> None:
    with conn.transaction():
        db.as_owner(conn, TOKEN_A)
        arms = conn.execute("select arm::text from recommendations").fetchall()
        conn.execute("reset role")
    assert arms == [("treatment",)]
    assert count(conn, "recommendations") == 4  # all stored, only treatment visible


# --- ₹ rule: SQL view == Python ---------------------------------------------------------


def test_core_item_day_money_matches_python(
    conn: psycopg.Connection, two_businesses: dict[str, uuid.UUID]
) -> None:
    a, item_a = two_businesses["a"], two_businesses["item_a"]
    cases = [  # (made, leftover, sold_out_at, demand_est or None)
        (40, 5, None, None),
        (40, 0, None, None),
        (40, 0, "12:00", 70.5),
        (12, 0, "19:00", 12.4),
    ]
    for offset, (made, leftover, sold_out, demand) in enumerate(cases, start=10):
        day = dt.date(2026, 12, offset)
        insert_log(conn, a, item_a, day, made, leftover, sold_out)
        if demand is not None:
            conn.execute(
                "insert into demand_estimates (item_id, log_date, demand_est, method)"
                " values (%s, %s, %s, 'test')",
                (item_a, day, demand),
            )
    rows = conn.execute(
        """select made_qty, demand_est, unit_price, unit_cost, salvage_value,
                  waste_money, lost_sales_money
           from core_item_day where item_id = %s and log_date >= '2026-12-10'
           order by log_date""",
        (item_a,),
    ).fetchall()
    data = np.array(rows, dtype=float)
    loss = money_lost(data[:, 0], data[:, 1], data[:, 2], data[:, 3], data[:, 4])
    np.testing.assert_allclose(data[:, 5], loss.waste_money)
    np.testing.assert_allclose(data[:, 6], loss.lost_sales_money)


def test_load_migrations_rejects_bad_names(tmp_path: Path) -> None:
    (tmp_path / "001_short.sql").write_text("select 1", encoding="utf-8")
    with pytest.raises(db.MigrationError, match="bad migration file name"):
        db.load_migrations(tmp_path)


def test_checksum_ignores_line_endings() -> None:
    lf = db.Migration("0001", "0001_x.sql", "create table t (id int);\nselect 1;\n")
    crlf = db.Migration("0001", "0001_x.sql", "create table t (id int);\r\nselect 1;\r\n")
    assert lf.checksum == crlf.checksum
    assert lf.checksum != db.Migration("0001", "0001_x.sql", "select 2;\n").checksum
