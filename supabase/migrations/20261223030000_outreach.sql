-- Which professors each student emailed, and what came of it.
--
-- Run it once, after the accounts file: paste it into the SQL Editor and press Run.
-- Until then the website works as before, but marking an email as sent doesn't stick.

begin;

-- The student marks these by hand: IceBreaker can't see anyone's email.
-- `remind_on` is when the website suggests a follow-up, or null for no reminder.
create table public.outreach (
  user_id uuid not null references auth.users (id) on delete cascade,
  professor_id text not null check (char_length(professor_id) <= 200),
  name text not null check (char_length(name) <= 300),
  department text not null default '' check (char_length(department) <= 300),
  q text not null default '' check (char_length(q) <= 300),
  status text not null check (status in ('sent', 'replied', 'meeting')),
  sent_on date not null,
  remind_on date,
  primary key (user_id, professor_id)
);

alter table public.outreach enable row level security;

-- Start from nothing, because older projects open every new table to everyone.
revoke all on public.outreach from public, anon, authenticated;
grant select, insert, update, delete on public.outreach to authenticated;

create policy "Students manage their own outreach"
  on public.outreach for all to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

-- The professors that 5 or more students emailed in the last week, so that the website can
-- suggest others first. It gives no numbers and never says who emailed them.
create function public.busy_professors() returns setof text
language sql stable security definer set search_path = ''
as $$
  select professor_id from public.outreach
  where sent_on between current_date - 7 and current_date + 1
  group by professor_id having count(*) >= 5
$$;

revoke all on function public.busy_professors() from public, anon;
grant execute on function public.busy_professors() to authenticated;

-- Two more reports for the owner. A booked meeting counts as a reply too. In the SQL Editor:
--   select * from private.outreach_totals;
--   select * from private.outreach_by_week;
create view private.outreach_totals as
select
  count(distinct user_id) as students,
  count(*) as emails_sent,
  count(*) filter (where status in ('replied', 'meeting')) as replies,
  count(*) filter (where status = 'meeting') as meetings,
  round(100.0 * count(*) filter (where status in ('replied', 'meeting'))
        / nullif(count(*), 0)) as reply_percent
from public.outreach;

-- By the week an email was sent, starting on Monday. The newest weeks look low at
-- first, because replies take time.
create view private.outreach_by_week as
select
  date_trunc('week', sent_on)::date as week,
  count(distinct user_id) as students,
  count(*) as emails_sent,
  count(*) filter (where status in ('replied', 'meeting')) as replies,
  count(*) filter (where status = 'meeting') as meetings,
  round(100.0 * count(*) filter (where status in ('replied', 'meeting'))
        / count(*)) as reply_percent
from public.outreach
group by 1
order by 1 desc;

commit;
