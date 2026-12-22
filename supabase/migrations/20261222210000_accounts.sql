-- What IceBreaker keeps for students who sign in.
--
-- Run it once: paste the whole file into the SQL Editor of your Supabase project
-- and press Run. docs/SUPABASE_SETUP.md has every step.
--
-- Supabase itself keeps each account (email, name and picture from Google, when
-- they signed up and last signed in) in auth.users. The tables here hold only
-- saved professors, their drafts and daily counts. No search history is kept: the
-- only topics stored are those of a saved professor or a saved draft.
--
-- The website's key is public, so these rules are what protects the data: every
-- table has row level security, and a student can only reach their own rows.
-- Deleting an account deletes everything in these tables that belongs to it.

begin;

-- Starred professors. `q` is what the student was searching for.
create table public.saved_professors (
  user_id uuid not null references auth.users (id) on delete cascade,
  professor_id text not null check (char_length(professor_id) <= 200),
  name text not null check (char_length(name) <= 300),
  department text not null default '' check (char_length(department) <= 300),
  q text not null default '' check (char_length(q) <= 300),
  saved_at timestamptz not null default now(),
  primary key (user_id, professor_id)
);

-- Drafts the student edited, or that belong to a professor they starred. Each
-- draft is written at random, so `original_*` keeps the text to undo back to.
create table public.drafts (
  user_id uuid not null references auth.users (id) on delete cascade,
  professor_id text not null check (char_length(professor_id) <= 200),
  q text not null default '' check (char_length(q) <= 300),
  subject text not null check (char_length(subject) <= 1000),
  body text not null check (char_length(body) <= 20000),
  original_subject text check (char_length(original_subject) <= 1000),
  original_body text check (char_length(original_body) <= 20000),
  updated_at timestamptz not null default now(),
  primary key (user_id, professor_id, q)
);

-- How often each student searched and opened a draft on each day. Counts only.
create table public.daily_usage (
  user_id uuid not null references auth.users (id) on delete cascade,
  day date not null,
  searches integer not null default 0,
  drafts_opened integer not null default 0,
  primary key (user_id, day)
);

alter table public.saved_professors enable row level security;
alter table public.drafts enable row level security;
alter table public.daily_usage enable row level security;

-- Start from nothing, because older projects open every new table to everyone.
revoke all on public.saved_professors, public.drafts, public.daily_usage
  from public, anon, authenticated;
grant select, insert, delete on public.saved_professors to authenticated;
grant select, insert, update, delete on public.drafts to authenticated;
grant select on public.daily_usage to authenticated;

create policy "Students manage their own saved professors"
  on public.saved_professors for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

create policy "Students manage their own drafts"
  on public.drafts for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

create policy "Students see their own usage"
  on public.daily_usage for select to authenticated
  using ((select auth.uid()) = user_id);

-- Adds one to today's count. It is the only way the website can write to
-- daily_usage, so nobody can edit past days or anyone else's numbers.
create function public.count_usage(kind text) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  if auth.uid() is null then
    raise exception 'Sign in first';
  end if;
  if kind is null or kind not in ('search', 'draft') then
    raise exception 'Unknown kind of use';
  end if;
  insert into public.daily_usage as today (user_id, day, searches, drafts_opened)
  values (auth.uid(), (now() at time zone 'America/Los_Angeles')::date,
          (kind = 'search')::integer, (kind = 'draft')::integer)
  on conflict (user_id, day) do update
    set searches = today.searches + excluded.searches,
        drafts_opened = today.drafts_opened + excluded.drafts_opened;
end;
$$;

-- Lets students delete their own account, and everything stored with it.
create function public.delete_my_account() returns void
language plpgsql security definer set search_path = ''
as $$
begin
  if auth.uid() is null then
    raise exception 'Sign in first';
  end if;
  delete from auth.users where id = auth.uid();
end;
$$;

revoke all on function public.count_usage(text), public.delete_my_account()
  from public, anon;
grant execute on function public.count_usage(text), public.delete_my_account()
  to authenticated;

-- Two reports for the owner. The website can't read this schema. In the SQL Editor:
--   select * from private.users;
--   select * from private.usage_by_day;
create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

create view private.users as
select
  u.email,
  (u.created_at at time zone 'America/Los_Angeles')::date as signed_up,
  greatest((u.last_sign_in_at at time zone 'America/Los_Angeles')::date,
           (select max(d.day) from public.daily_usage d where d.user_id = u.id)) as last_seen,
  (select coalesce(sum(d.searches), 0) from public.daily_usage d where d.user_id = u.id) as searches,
  (select coalesce(sum(d.drafts_opened), 0) from public.daily_usage d where d.user_id = u.id) as drafts_opened,
  (select count(*) from public.saved_professors s where s.user_id = u.id) as saved_professors,
  (select count(*) from public.drafts d where d.user_id = u.id) as saved_drafts
from auth.users u
order by signed_up desc, u.email;

create view private.usage_by_day as
with signups as (
  select (created_at at time zone 'America/Los_Angeles')::date as day, count(*) as new_users
  from auth.users group by 1
), activity as (
  select day, count(*) as active_users, sum(searches) as searches,
         sum(drafts_opened) as drafts_opened
  from public.daily_usage group by 1
)
select day,
       coalesce(new_users, 0) as new_users,
       coalesce(active_users, 0) as active_users,
       coalesce(searches, 0) as searches,
       coalesce(drafts_opened, 0) as drafts_opened
from signups full join activity using (day)
order by day desc;

commit;
