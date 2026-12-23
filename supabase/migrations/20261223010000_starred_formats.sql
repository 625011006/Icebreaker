-- The email formats each student starred, so that new drafts start in one of them.
--
-- Run it once, after the accounts file: paste it into the SQL Editor and press Run.
-- Until then the website works as before, but starring a format doesn't stick.

begin;

-- `format` is a format's name in backend/draft/formats.txt.
create table public.starred_formats (
  user_id uuid not null references auth.users (id) on delete cascade,
  format text not null check (char_length(format) <= 100),
  starred_at timestamptz not null default now(),
  primary key (user_id, format)
);

alter table public.starred_formats enable row level security;

-- Start from nothing, because older projects open every new table to everyone.
revoke all on public.starred_formats from public, anon, authenticated;
grant select, insert, delete on public.starred_formats to authenticated;

create policy "Students manage their own starred formats"
  on public.starred_formats for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

commit;
