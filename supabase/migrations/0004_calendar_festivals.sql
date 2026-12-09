-- 0004 · Calendar: festivals that are not gazetted holidays (e.g. Raksha Bandhan, Bhai Duj)
-- still need a name. 0001 allowed a name only on holidays; allow it on festival days too.

alter table calendar drop constraint calendar_check;
alter table calendar add constraint calendar_name_needs_flag
    check (holiday_name is null or is_holiday or festival_flag);
comment on table calendar is
    'India-wide public holidays (is_holiday) and food-relevant festivals (festival_flag). '
    'Source: python-holidays India (S40). State-level holidays are not included.';
