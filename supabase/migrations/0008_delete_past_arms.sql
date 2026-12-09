-- 0008 · Let deleting a business remove its experiment calendar (FR-19, US-21).
-- The 0001 guard locks an arm once its day has started, so `delete-business` failed for
-- any business with a started day (found in UAT, TC-21.1). When the business row is
-- already gone, the delete is the cascade from erasing the business: allow it.
-- Changing or deleting a started arm of a business that still exists stays locked.

create or replace function experiment_assignment_guard() returns trigger
language plpgsql
set search_path from current
as $$
declare
    tz    text;
    today date;
begin
    select timezone into tz from businesses where id = old.business_id;
    if not found and tg_op = 'DELETE' then
        return old;
    end if;
    today := (now() at time zone coalesce(tz, 'Asia/Kolkata'))::date;
    if old.date <= today then
        raise exception 'experiment arm for % is locked: the day has started', old.date
            using errcode = 'check_violation';
    end if;
    return case when tg_op = 'DELETE' then old else new end;
end;
$$;
