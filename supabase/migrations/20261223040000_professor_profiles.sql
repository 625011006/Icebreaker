-- Lets professors claim their listing: say whether they take undergraduates, post an
-- opening, correct their title, or hide the listing.
--
-- Run it once, after the accounts file: paste it into the SQL Editor and press Run.
-- Until then the website works as before, and nobody can claim a profile.
--
-- A claim belongs to an email address, and the website puts it on the professor listed
-- with that address. So what protects a listing is that you can only save a claim for an
-- address Google says is yours.

begin;

create table public.professor_profiles (
  email text primary key check (email = lower(email) and char_length(email) <= 200),
  user_id uuid not null default auth.uid() references auth.users (id) on delete cascade,
  hidden boolean not null default false,
  taking text not null default '' check (taking in ('', 'yes', 'no')),
  title text not null default '' check (char_length(title) <= 200),
  about text not null default '' check (char_length(about) <= 1000),
  looking_for text not null default '' check (char_length(looking_for) <= 600),
  contact text not null default '' check (char_length(contact) <= 400),
  opening text not null default '' check (char_length(opening) <= 280),
  -- For the owner only: anything else that is wrong with the listing.
  correction text not null default '' check (char_length(correction) <= 1000),
  updated_at timestamptz not null default now()
);

-- Professors who sign in with another address than the one they are listed with, such as
-- abc123@uci.edu for my.name@uci.edu. Only the owner can add to it: see below.
create table private.professor_addresses (
  signs_in_as text not null check (signs_in_as = lower(signs_in_as)),
  listed_as text not null check (listed_as = lower(listed_as)),
  primary key (signs_in_as, listed_as)
);

-- The addresses the visitor may claim. It reads what Google said at sign-in, because the
-- address of the account itself can also come from a password sign-up, and people can
-- edit the details in their own token.
create function public.my_professor_emails() returns setof text
language sql stable security definer set search_path = ''
as $$
  with mine as (
    select lower(i.identity_data ->> 'email') as email
    from auth.identities i
    where i.user_id = auth.uid() and i.provider = 'google'
      and i.identity_data ->> 'email_verified' = 'true'
  )
  select email from mine where email is not null
  union
  select a.listed_as from private.professor_addresses a join mine on a.signs_in_as = mine.email
$$;

alter table public.professor_profiles enable row level security;

-- Start from nothing, because older projects open every new table to everyone.
revoke all on public.professor_profiles from public, anon, authenticated;
grant select, insert, update on public.professor_profiles to authenticated;

create policy "Professors see their own profile"
  on public.professor_profiles for select to authenticated
  using ((select auth.uid()) = user_id);

create policy "Professors claim only their own address"
  on public.professor_profiles for insert to authenticated
  with check ((select auth.uid()) = user_id
              and email in (select public.my_professor_emails()));

create policy "Professors change only their own profile"
  on public.professor_profiles for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id
              and email in (select public.my_professor_emails()));

-- The date is what ends an opening, so it can't come from the browser.
create function private.set_updated_at() returns trigger
language plpgsql set search_path = ''
as $$ begin new.updated_at := now(); return new; end $$;

create trigger set_updated_at before insert or update on public.professor_profiles
  for each row execute function private.set_updated_at();

-- What the website shows to signed-in students. It is one value and not rows, because
-- Supabase cuts long lists off, and a hidden professor past the cut would show again.
-- Openings end 90 days after the last save.
create function public.listed_profiles() returns jsonb
language sql stable security definer set search_path = ''
as $$
  select coalesce(jsonb_agg(case
    when hidden then jsonb_build_object('email', email, 'hidden', true)
    else jsonb_build_object(
      'email', email, 'hidden', false, 'taking', taking, 'title', title, 'about', about,
      'looking_for', looking_for, 'contact', contact,
      'opening', case when updated_at > now() - interval '90 days' then opening else '' end,
      'updated_at', updated_at)
  end), '[]'::jsonb)
  from public.professor_profiles
$$;

revoke all on function public.my_professor_emails(), public.listed_profiles()
  from public, anon;
grant execute on function public.my_professor_emails(), public.listed_profiles()
  to authenticated;

-- For the owner, in the SQL Editor. Who claimed a profile, with their corrections:
--   select * from private.professor_profiles;
-- To let someone in who signs in with another address than the one they are listed with.
-- First make sure it is them, by writing to the LISTED address and getting an answer:
--   select private.link_professor('abc123@uci.edu', 'my.name@uci.edu');
create view private.professor_profiles as
select p.email as listed_as, u.email as signs_in_as, p.hidden, p.taking, p.opening,
       p.correction, p.title, p.about, p.looking_for, p.contact,
       (p.updated_at at time zone 'America/Los_Angeles')::date as updated
from public.professor_profiles p join auth.users u on u.id = p.user_id
order by p.updated_at desc;

create function private.link_professor(signs_in_as text, listed_as text) returns void
language sql set search_path = ''
as $$
  insert into private.professor_addresses
  values (lower(trim(signs_in_as)), lower(trim(listed_as))) on conflict do nothing
$$;

commit;
