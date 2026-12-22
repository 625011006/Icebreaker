-- Something harmless for the website to ask for a few times a day, because Supabase
-- pauses free projects that nobody uses for a week. It reads and changes nothing.
--
-- Run it once, after the accounts file: paste it into the SQL Editor and press Run.

create function public.keep_awake() returns timestamptz
language sql set search_path = ''
as $$ select now() $$;

revoke all on function public.keep_awake() from public, anon, authenticated;
grant execute on function public.keep_awake() to anon;
