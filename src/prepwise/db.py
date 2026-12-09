"""Database access: connections and SQL migrations (``supabase/migrations/NNNN_name.sql``)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql
from pydantic import SecretStr

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"
MIGRATION_RE = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
OWNER_ROLE = "prepwise_owner_view"

LEDGER_SQL = """
create table if not exists schema_migrations (
    version    text primary key,
    name       text not null,
    checksum   text not null,
    applied_at timestamptz not null default now()
);
alter table schema_migrations enable row level security;  -- operator-only, no policies
"""


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        # Line endings are normalised so a CRLF checkout (Windows) matches the LF original.
        normalised = self.sql.replace("\r\n", "\n").replace("\r", "\n")
        return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


class MigrationError(RuntimeError):
    """The migrations on disk and in the database disagree."""


def load_migrations(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """Read migrations in version order; fail on bad names or duplicate versions."""
    migrations: list[Migration] = []
    for path in sorted(directory.glob("*.sql")):
        match = MIGRATION_RE.match(path.name)
        if match is None:
            raise MigrationError(f"bad migration file name: {path.name} (want NNNN_name.sql)")
        migrations.append(Migration(match.group(1), path.name, path.read_text(encoding="utf-8")))
    versions = [m.version for m in migrations]
    if len(set(versions)) != len(versions):
        raise MigrationError("two migrations share a version number")
    return migrations


def connect(url: SecretStr, timeout_s: float = 20.0) -> psycopg.Connection:
    # prepare_threshold=None keeps it safe behind Supabase's transaction pooler.
    return psycopg.connect(
        url.get_secret_value(), connect_timeout=int(timeout_s), prepare_threshold=None
    )


def pending(conn: psycopg.Connection, migrations: list[Migration]) -> list[Migration]:
    """Migrations not yet applied. Fails if an applied file has since been edited or removed."""
    with conn.transaction():
        conn.execute(LEDGER_SQL)
        applied = dict(conn.execute("select version, checksum from schema_migrations").fetchall())
    on_disk = {m.version: m for m in migrations}
    for version, checksum in applied.items():
        if version not in on_disk:
            raise MigrationError(f"migration {version} is applied but missing on disk")
        if on_disk[version].checksum != checksum:
            raise MigrationError(
                f"{on_disk[version].name} changed after it was applied; add a new migration instead"
            )
    return [m for m in migrations if m.version not in applied]


def migrate(conn: psycopg.Connection, migrations: list[Migration]) -> list[str]:
    """Apply pending migrations, each in its own transaction. Returns the names applied."""
    applied: list[str] = []
    for m in pending(conn, migrations):
        with conn.transaction():
            conn.execute(m.sql.encode("utf-8"))  # bytes: run as a plain multi-statement script
            conn.execute(
                "insert into schema_migrations (version, name, checksum) values (%s, %s, %s)",
                (m.version, m.name, m.checksum),
            )
        applied.append(m.name)
    return applied


def as_owner(conn: psycopg.Connection, token: str) -> None:
    """Inside a transaction: act as the owner view for the business this token belongs to.

    Both settings are transaction-local, so they end with the transaction.
    """
    conn.execute(sql.SQL("set local role {}").format(sql.Identifier(OWNER_ROLE)))
    conn.execute("select set_config('prepwise.owner_token', %s, true)", (token,))


def hash_token(token: str) -> str:
    """sha256 hex, matching current_business_id() in 0002_security.sql."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
