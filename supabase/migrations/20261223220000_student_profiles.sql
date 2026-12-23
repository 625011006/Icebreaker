-- What students say about themselves: name, major, year, interests, a few lines about
-- them, their settings and a resume.
--
-- Run it once, after the accounts file: paste it into the SQL Editor and press Run.
-- Until then the website works as before, without the welcome step or student profiles.
--
-- Only the student can read these rows. Professors and other students can't, and nothing
-- here is sent with an email.

begin;

-- A row exists once the student has answered or skipped the welcome step.
create table public.student_profiles (
  user_id uuid primary key default auth.uid() references auth.users (id) on delete cascade,
  name text not null default '' check (char_length(name) <= 100),
  school text not null default 'UCI' check (char_length(school) <= 100),
  major text not null default '' check (char_length(major) <= 100),
  year text not null default ''
    check (year in ('', 'first', 'second', 'third', 'fourth', 'fifth')),
  interests text not null default '' check (char_length(interests) <= 300),
  about text not null default '' check (char_length(about) <= 1000),
  -- Settings: put the name, year and major into drafts, and when to suggest a follow-up.
  fill_drafts boolean not null default true,
  follow_up_days smallint not null default 7 check (follow_up_days in (0, 7, 14)),
  updated_at timestamptz not null default now()
);

-- One PDF for each student. It is kept here and not in Supabase's file storage, so that
-- deleting the account always deletes the resume too. The limit is 2 MB.
create table public.student_resumes (
  user_id uuid primary key default auth.uid() references auth.users (id) on delete cascade,
  name text not null check (char_length(name) between 1 and 200),
  content bytea not null check (octet_length(content) <= 2097152
                                and substring(content from 1 for 5) = '%PDF-'::bytea),
  uploaded_at timestamptz not null default now()
);

alter table public.student_profiles enable row level security;
alter table public.student_resumes enable row level security;

-- Start from nothing, because older projects open every new table to everyone.
revoke all on public.student_profiles, public.student_resumes
  from public, anon, authenticated;
grant select, insert, update, delete on public.student_profiles, public.student_resumes
  to authenticated;

create policy "Students manage their own profile"
  on public.student_profiles for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

create policy "Students manage their own resume"
  on public.student_resumes for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

commit;
