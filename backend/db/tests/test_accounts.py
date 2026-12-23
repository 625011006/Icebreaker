"""Runs the Supabase migration on a throwaway PostgreSQL and checks who can see what.

    python3 -m unittest backend.db.tests.test_accounts

Needs PostgreSQL's own programs (initdb, pg_ctl, psql) and is skipped without them.
It never touches a real Supabase project: the few parts of Supabase that the
migration relies on are imitated below.
"""

import glob
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

MIGRATIONS = sorted((Path(__file__).parents[3] / "supabase" / "migrations").glob("*.sql"))
ANA = "00000000-0000-0000-0000-00000000000a"
BEN = "00000000-0000-0000-0000-00000000000b"

# Supabase creates these before any migration runs. Its older projects also give
# the website full access to every new table, so the test starts from that.
SUPABASE = f"""
create role anon nologin;
create role authenticated nologin;
create schema auth;
create table auth.users (id uuid primary key, email text,
  created_at timestamptz default now(), last_sign_in_at timestamptz);
create table auth.identities (user_id uuid references auth.users on delete cascade,
  provider text, identity_data jsonb);
create function auth.uid() returns uuid language sql stable
  as $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
grant usage on schema public, auth to anon, authenticated;
grant execute on function auth.uid() to anon, authenticated;
alter default privileges in schema public grant all on tables to anon, authenticated;
alter default privileges in schema public grant all on functions to anon, authenticated;
"""


def program(name: str) -> str | None:
    found = shutil.which(name)
    return found or next(iter(sorted(glob.glob(f"/usr/lib/postgresql/*/bin/{name}"))), None)


@unittest.skipUnless(all(map(program, ("initdb", "pg_ctl", "psql"))), "needs PostgreSQL")
class Database(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # PostgreSQL refuses to run as root, which is what containers use.
        cls.as_user = ["runuser", "-u", "postgres", "--"] if os.geteuid() == 0 else []
        cls.dir = tempfile.mkdtemp(prefix="pg", dir="/tmp")  # socket paths must be short
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        if cls.as_user:
            shutil.chown(cls.dir, "postgres")
        data = f"{cls.dir}/data"
        cls.run_program("initdb", "-D", data, "-U", "postgres", "-A", "trust", "--no-sync")
        cls.run_program("pg_ctl", "-D", data, "-w", "-l", f"{cls.dir}/log",
                        "-o", f"-k {cls.dir} -c listen_addresses='' -c fsync=off", "start")
        cls.addClassCleanup(cls.run_program, "pg_ctl", "-D", data, "-m", "immediate", "stop")
        cls.sql(SUPABASE)
        for file in MIGRATIONS:
            cls.sql(file.read_text())

    @classmethod
    def run_program(cls, name, *args, **kwargs):
        # Not captured: the server would keep the pipe open and this would never return.
        subprocess.run([*cls.as_user, program(name), *args], check=True, cwd="/",
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)

    @classmethod
    def sql(cls, text: str) -> str:
        done = subprocess.run(
            [*cls.as_user, program("psql"), "-h", cls.dir, "-U", "postgres", "-qAtX",
             "-v", "ON_ERROR_STOP=1"], input=text, capture_output=True, text=True, cwd="/")
        if done.returncode:
            raise PermissionError(done.stderr)
        return done.stdout.strip()

    def as_student(self, user: str | None, text: str) -> str:
        """Run as the website does: signed in as `user`, or not signed in."""
        role = "authenticated" if user else "anon"
        return self.sql(f"set role {role}; set request.jwt.claim.sub = '{user or ''}'; {text}")

    def setUp(self):
        self.sql(f"""truncate auth.users cascade;
            insert into auth.users (id, email, last_sign_in_at) values
            ('{ANA}', 'ana@example.com', now()), ('{BEN}', 'ben@example.com', null);""")
        self.as_student(ANA, f"""
            insert into public.saved_professors (user_id, professor_id, name)
              values ('{ANA}', 'ada-lovelace', 'Ada Lovelace');
            insert into public.drafts (user_id, professor_id, subject, body)
              values ('{ANA}', 'ada-lovelace', 'Hi', 'Hello');
            insert into public.starred_formats (user_id, format)
              values ('{ANA}', 'two sentences');
            insert into public.outreach (user_id, professor_id, name, status, sent_on, remind_on)
              values ('{ANA}', 'ada-lovelace', 'Ada Lovelace', 'sent', '2026-12-23', '2026-12-30');
            select public.count_usage('search');
            select public.count_usage('search');
            select public.count_usage('draft');""")


class Accounts(Database):
    TABLES = ("saved_professors", "drafts", "daily_usage", "starred_formats", "outreach")

    def test_students_see_their_own_rows_and_nobody_elses(self):
        for table in self.TABLES:
            count = f"select count(*) from public.{table}"
            self.assertEqual(self.as_student(ANA, count), "1", table)
            self.assertEqual(self.as_student(BEN, count), "0", table)

    def test_signed_out_visitors_reach_nothing(self):
        for table in self.TABLES:
            with self.assertRaisesRegex(PermissionError, "permission denied", msg=table):
                self.as_student(None, f"select * from public.{table}")
        for call in ("count_usage('search')", "delete_my_account()"):
            with self.assertRaisesRegex(PermissionError, "permission denied", msg=call):
                self.as_student(None, f"select public.{call}")

    def test_the_daily_visit_works_without_signing_in(self):
        self.assertTrue(self.as_student(None, "select public.keep_awake()"))

    def test_a_student_cannot_write_as_someone_else(self):
        with self.assertRaisesRegex(PermissionError, "row-level security"):
            self.as_student(BEN, f"""insert into public.saved_professors
                (user_id, professor_id, name) values ('{ANA}', 'x', 'X')""")
        with self.assertRaisesRegex(PermissionError, "row-level security"):
            self.as_student(BEN, f"""insert into public.starred_formats
                (user_id, format) values ('{ANA}', 'classic')""")
        self.as_student(BEN, "delete from public.starred_formats")
        self.assertEqual(self.sql("select count(*) from public.starred_formats"), "1")
        with self.assertRaisesRegex(PermissionError, "row-level security"):
            self.as_student(BEN, f"""insert into public.outreach (user_id, professor_id,
                name, status, sent_on) values ('{ANA}', 'x', 'X', 'sent', '2026-12-23')""")
        self.as_student(BEN, "update public.outreach set status = 'replied'")
        self.as_student(BEN, "delete from public.outreach")
        self.assertEqual(self.sql("select status from public.outreach"), "sent")
        with self.assertRaisesRegex(PermissionError, "row-level security"):
            self.as_student(ANA, f"update public.drafts set user_id = '{BEN}'")
        self.as_student(BEN, "update public.drafts set body = 'changed'")
        self.as_student(BEN, "delete from public.drafts; delete from public.saved_professors")
        self.assertEqual(self.sql("select body from public.drafts"), "Hello")
        self.assertEqual(self.sql("select count(*) from public.saved_professors"), "1")

    def test_usage_is_counted_and_cannot_be_edited(self):
        counts = "select searches, drafts_opened from public.daily_usage"
        self.assertEqual(self.as_student(ANA, counts), "2|1")
        with self.assertRaisesRegex(PermissionError, "permission denied"):
            self.as_student(ANA, "update public.daily_usage set searches = 999")
        with self.assertRaisesRegex(PermissionError, "Unknown kind"):
            self.as_student(ANA, "select public.count_usage('other')")

    def test_deleting_an_account_deletes_only_that_students_data(self):
        self.as_student(BEN, "select public.count_usage('search')")
        self.as_student(ANA, "select public.delete_my_account()")
        self.assertEqual(self.sql("select email from auth.users"), "ben@example.com")
        self.assertEqual(self.sql("select count(*) from public.saved_professors"), "0")
        self.assertEqual(self.sql("select count(*) from public.drafts"), "0")
        self.assertEqual(self.sql("select count(*) from public.starred_formats"), "0")
        self.assertEqual(self.sql("select count(*) from public.outreach"), "0")
        self.assertEqual(self.sql("select user_id from public.daily_usage"), BEN)

    def test_only_known_outcomes_are_kept(self):
        self.as_student(ANA, "update public.outreach set status = 'meeting', remind_on = null")
        with self.assertRaisesRegex(PermissionError, "check constraint"):
            self.as_student(ANA, "update public.outreach set status = 'other'")

    def test_a_professor_is_busy_after_five_emails_in_a_week(self):
        busy = "select public.busy_professors()"
        def email(first: int, last: int, days_ago: int):
            self.sql(f"""with students as (
                  insert into auth.users (id) select gen_random_uuid()
                  from generate_series({first}, {last}) returning id)
                insert into public.outreach (user_id, professor_id, name, status, sent_on)
                select id, 'busy', 'Busy', 'sent', current_date - {days_ago} from students""")
        email(1, 4, 2)
        email(5, 9, 20)
        self.assertEqual(self.as_student(BEN, busy), "")
        email(10, 10, 0)
        self.assertEqual(self.as_student(BEN, busy), "busy")
        with self.assertRaisesRegex(PermissionError, "permission denied"):
            self.as_student(None, busy)

    def test_the_outreach_reports_add_up_and_are_hidden_from_students(self):
        totals = "select * from private.outreach_totals"
        self.as_student(BEN, f"""insert into public.outreach
            (user_id, professor_id, name, status, sent_on) values
            ('{BEN}', 'ada-lovelace', 'Ada Lovelace', 'replied', '2026-12-21'),
            ('{BEN}', 'alan-turing', 'Alan Turing', 'meeting', '2026-12-20')""")
        self.assertEqual(self.sql(totals), "2|3|2|1|67")
        self.assertEqual(self.sql("select * from private.outreach_by_week"),
                         "2026-12-21|2|2|1|0|50\n2026-12-14|1|1|1|1|100")
        self.sql("delete from public.outreach")
        self.assertEqual(self.sql(totals), "0|0|0|0|")
        for view in ("outreach_totals", "outreach_by_week"):
            with self.assertRaisesRegex(PermissionError, "permission denied"):
                self.as_student(ANA, f"select * from private.{view}")

    def test_the_owner_reports_add_up_and_are_hidden_from_students(self):
        self.assertEqual(
            self.sql("""select email, searches, drafts_opened, saved_professors, saved_drafts
                        from private.users order by email"""),
            "ana@example.com|2|1|1|1\nben@example.com|0|0|0|0")
        self.assertEqual(
            self.sql("""select sum(new_users), sum(active_users), sum(searches),
                        sum(drafts_opened) from private.usage_by_day"""), "2|1|2|1")
        for view in ("users", "usage_by_day"):
            with self.assertRaisesRegex(PermissionError, "permission denied"):
                self.as_student(ANA, f"select * from private.{view}")


class StudentProfiles(Database):
    PDF = r"'\x255044462d312e37'"  # %PDF-1.7

    def setUp(self):
        super().setUp()
        self.as_student(ANA, f"""
            insert into public.student_profiles (major, year) values ('Chemistry', 'second');
            insert into public.student_resumes (name, content) values ('cv.pdf', {self.PDF});""")

    def test_only_the_student_reaches_their_profile_and_resume(self):
        for table, change in (("student_profiles", "major = 'Art'"),
                              ("student_resumes", "name = 'other.pdf'")):
            count = f"select count(*) from public.{table}"
            self.assertEqual(self.as_student(ANA, count), "1", table)
            self.assertEqual(self.as_student(BEN, count), "0", table)
            self.as_student(BEN, f"update public.{table} set {change}")
            self.as_student(BEN, f"delete from public.{table}")
            self.assertEqual(self.sql(f"{count} where not ({change})"), "1", table)
            with self.assertRaisesRegex(PermissionError, "permission denied", msg=table):
                self.as_student(None, f"select * from public.{table}")
            with self.assertRaisesRegex(PermissionError, "row-level security", msg=table):
                self.as_student(ANA, f"update public.{table} set user_id = '{BEN}'")
        for insert in (f"student_profiles (user_id) values ('{ANA}')",
                       f"student_resumes values ('{ANA}', 'x.pdf', {self.PDF})"):
            with self.assertRaisesRegex(PermissionError, "row-level security"):
                self.as_student(BEN, f"insert into public.{insert}")

    def test_a_resume_is_a_pdf_of_at_most_two_megabytes(self):
        sized = "update public.student_resumes set content = '%PDF-'::bytea || " \
                "decode(repeat('00', {}), 'hex')"
        self.as_student(ANA, sized.format(2097152 - 5))
        for refused in (sized.format(2097152 - 4),
                        "update public.student_resumes set content = '<html>'::bytea"):
            with self.assertRaisesRegex(PermissionError, "check constraint"):
                self.as_student(ANA, refused)

    def test_only_known_years_and_reminders_are_kept(self):
        for refused in ("year = 'ninth'", "follow_up_days = 3"):
            with self.assertRaisesRegex(PermissionError, "check constraint"):
                self.as_student(ANA, f"update public.student_profiles set {refused}")

    def test_deleting_the_account_deletes_the_profile_and_the_resume(self):
        self.as_student(ANA, "select public.delete_my_account()")
        for table in ("student_profiles", "student_resumes"):
            self.assertEqual(self.sql(f"select count(*) from public.{table}"), "0")


class ProfessorProfiles(Database):
    """Ada is a professor. Ben is a student who would like to be one."""

    def setUp(self):
        super().setUp()
        self.sql("truncate private.professor_addresses")
        self.google(ANA, "Ada@uci.edu")
        self.google(BEN, "ben@uci.edu")

    def google(self, user, email, verified="true", provider="google"):
        self.sql(f"""delete from auth.identities where user_id = '{user}';
            insert into auth.identities values ('{user}', '{provider}',
              '{{"email": "{email}", "email_verified": {verified}}}')""")

    def claim(self, user, email="ada@uci.edu", **fields):
        names = "".join(f", {name}" for name in fields)
        values = "".join(f", '{value}'" for value in fields.values())
        self.as_student(user, f"""insert into public.professor_profiles (email{names})
            values ('{email}'{values})""")

    def shown(self, user=BEN):
        return json.loads(self.as_student(user, "select public.listed_profiles()"))

    def refused(self, *args, **kwargs):
        with self.assertRaisesRegex(PermissionError, "row-level security"):
            self.claim(*args, **kwargs)

    def test_a_professor_claims_their_own_address_and_students_see_it(self):
        self.claim(ANA, taking="yes", opening="Two students", correction="Not my paper")
        [profile] = self.shown()
        self.assertEqual((profile["email"], profile["taking"], profile["opening"]),
                         ("ada@uci.edu", "yes", "Two students"))
        self.assertNotIn("correction", profile)
        self.assertEqual(self.sql("select correction from private.professor_profiles"),
                         "Not my paper")

    def test_nobody_claims_another_address(self):
        self.refused(BEN)
        self.claim(BEN, "ben@uci.edu")
        with self.assertRaisesRegex(PermissionError, "row-level security"):
            self.as_student(BEN, "update public.professor_profiles set email = 'ada@uci.edu'")

    def test_only_an_address_google_verified_counts(self):
        # The account's own address is Ada's here, as after a password sign-up.
        self.sql(f"update auth.users set email = 'ada@uci.edu' where id = '{BEN}'")
        self.refused(BEN)
        self.google(BEN, "ada@uci.edu", provider="email")
        self.refused(BEN)
        self.google(BEN, "ada@uci.edu", verified="false")
        self.refused(BEN)

    def test_nobody_reads_or_changes_anothers_profile(self):
        self.claim(ANA, correction="Private", title="Professor")
        self.assertEqual(
            self.as_student(BEN, "select count(*) from public.professor_profiles"), "0")
        self.as_student(BEN, "update public.professor_profiles set title = 'Clown'")
        self.assertEqual(self.shown()[0]["title"], "Professor")
        with self.assertRaisesRegex(PermissionError, "permission denied"):
            self.as_student(BEN, "delete from public.professor_profiles")
        with self.assertRaisesRegex(PermissionError, "row-level security"):
            self.as_student(ANA, f"update public.professor_profiles set user_id = '{BEN}'")
        for text in ("select * from public.professor_profiles",
                     "select public.listed_profiles()", "select public.my_professor_emails()"):
            with self.assertRaisesRegex(PermissionError, "permission denied"):
                self.as_student(None, text)

    def test_a_hidden_profile_gives_nothing_else_away(self):
        self.claim(ANA, hidden="true", about="Secret plans")
        self.assertEqual(self.shown(), [{"email": "ada@uci.edu", "hidden": True}])

    def test_an_opening_ends_and_the_browser_cannot_set_the_date(self):
        self.claim(ANA, opening="Two students", updated_at="2099-01-01")
        self.assertLess(self.shown()[0]["updated_at"], "2099")
        self.sql("""alter table public.professor_profiles disable trigger all;
            update public.professor_profiles set updated_at = now() - interval '91 days';
            alter table public.professor_profiles enable trigger all""")
        self.assertEqual(self.shown()[0]["opening"], "")

    def test_only_the_owner_links_another_address(self):
        link = "select private.link_professor('Ada@uci.edu', 'Ada.One@uci.edu')"
        with self.assertRaisesRegex(PermissionError, "permission denied"):
            self.as_student(ANA, link)
        self.refused(ANA, "ada.one@uci.edu")
        self.sql(link)
        self.claim(ANA, "ada.one@uci.edu")
        self.refused(BEN, "ada.one@uci.edu")

    def test_deleting_the_account_removes_the_claim(self):
        self.claim(ANA, hidden="true")
        self.as_student(ANA, "select public.delete_my_account()")
        self.assertEqual(self.shown(), [])


if __name__ == "__main__":
    unittest.main()
