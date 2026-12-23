# Turn on sign-in with Supabase

Supabase is the online database that holds IceBreaker's accounts. Once you finish
these steps, students must sign in with Google to use the site, and you can see who
uses it. Until then the site works as before, without sign-in.

It takes about 20 minutes, all on free plans. If a page asks for a credit card or
offers a paid plan or free trial, skip it. Menu names can change a little over time.

**Keep three things private:** your Supabase database password, any Supabase
**secret** key, and the Google **client secret**. Don't paste them into a chat, an
email or the code. IceBreaker never needs the Supabase secret key.

## 1. Make the Supabase project

1. Go to https://supabase.com/dashboard and sign up.
2. Press **New project**. Pick the **Free** plan if it asks.
3. Name it `icebreaker`. Press **Generate a password** and save it in your password
   manager. Choose a region in the western US.
4. Press **Create new project** and wait until it is ready.

## 2. Make the tables

1. Open [the migration file](../supabase/migrations/20261222210000_accounts.sql) and
   copy all of it.
2. In Supabase, open **SQL Editor** in the left menu, paste it in and press **Run**.
3. If Supabase warns about the query, that is expected: the file sets who may read
   what. Go ahead. It should end with "Success. No rows returned".

4. Do the same with [the starred formats file](../supabase/migrations/20261223010000_starred_formats.sql).
   Then do the same with [the outreach file](../supabase/migrations/20261223030000_outreach.sql),
   which keeps track of the emails students send, and with
   [the professor profiles file](../supabase/migrations/20261223040000_professor_profiles.sql),
   which lets professors claim their profile, and with
   [the student profiles file](../supabase/migrations/20261223220000_student_profiles.sql),
   which adds the welcome step, student profiles and resumes. If you set the site up before one of
   these files existed, run just the ones you haven't run yet.

Run each file once only. A second run says "already exists" and changes nothing.

## 3. Let students sign in with Google

First, copy one address from Supabase:

1. Open **Authentication**, then **Sign In / Providers**, then **Google**.
2. Copy the **Callback URL**. It ends in `/auth/v1/callback`. Keep this tab open.

Then, in a new tab, tell Google about your site:

1. Go to https://console.cloud.google.com/auth/overview and sign in. Create a project
   called `icebreaker` if it asks.
2. Press **Get started**. Enter `IceBreaker` as the app name and your email address,
   choose **External** as the audience, and finish.
3. Open **Clients**, then **Create client**. Choose **Web application**.
4. Under **Authorized JavaScript origins**, add `http://localhost:3000`.
5. Under **Authorized redirect URIs**, add the address you copied from Supabase.
6. Press **Create**. Google shows a **client ID** and a **client secret**.

Back in the Supabase tab, turn Google on, paste both in, and press **Save**.

## 4. Tell Supabase where the site is

In Supabase, open **Authentication**, then **URL Configuration**.

1. Set **Site URL** to `http://localhost:3000`.
2. Under **Redirect URLs**, add `http://localhost:3000/**` with both stars.
3. Save.

## 5. Connect the site

1. In Terminal, run this. It makes a settings file and opens it in TextEdit:

   ```
   cd ~/IceBreaker/frontend && cp -n .env.example .env.local; open -e .env.local
   ```

2. In Supabase, press **Connect** at the top of your project. Copy the project URL and
   the **publishable** key, which starts with `sb_publishable_`, into the file:

   ```
   NEXT_PUBLIC_SUPABASE_URL=https://abcdefgh.supabase.co
   NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_...
   ```

3. Save the file. Git ignores it, so it never reaches GitHub.
4. Stop the site with Ctrl+C if it is running, and start it again:

   ```
   cd ~/IceBreaker && python3 start.py
   ```

Open http://localhost:3000 and sign in with Google.

## See who uses the site

In Supabase, open **SQL Editor** and run one of these:

```sql
select * from private.users;         -- each student: sign-up, last visit, searches, drafts
select * from private.usage_by_day;  -- totals for each day
select * from private.outreach_totals;   -- emails sent, replies and meetings so far
select * from private.outreach_by_week;  -- the same for each week
```

Students mark their own emails as sent and answered, so those numbers leave out anyone
who doesn't. Replies take time, so the newest weeks look low at first.

A search is counted once per visit, and reloading the page counts it again. What
students search for isn't recorded, except the topic of a saved professor or draft.
The sign-in page tells students what is kept. If you start keeping something else, change
`frontend/src/components/what-is-kept.tsx` too.

## Professors who claim their profile

A professor signs in with Google like anyone else. If Google says they own the address
they are listed with, the site offers them **Professor profile**. There they can say whether
they take undergraduates, post an opening, or hide themselves. Nobody else can edit it.

```sql
select * from private.professor_profiles;  -- who claimed one, and what they say is wrong
```

Every UCI professor can get a UCI Google account, but it may use another address than the
one in our list, such as `abc123@uci.edu` for `my.name@uci.edu`. The site then says "No
professor is listed with your address", and you can connect the two:

1. Write to the address **in our list** and ask if they want this. Go on only if they
   answer from there. Otherwise a student could take over a professor's profile.
2. Run this with the address they sign in with first, and the listed one second:

   ```sql
   select private.link_professor('abc123@uci.edu', 'my.name@uci.edu');
   ```

If a professor deletes their account, their profile goes back to what UCI lists, even if
it was hidden.

## What students say about themselves

New students are asked for their major and year, and can skip it. Those, their interests, a
few lines about them, their settings and one resume (a PDF of up to 2 MB) are in
`public.student_profiles` and `public.student_resumes`. Professors and other students can't
read them, and deleting an account deletes them. You can see them in Supabase, and the site
tells students so. The free plan holds 500 MB in all, which you can follow in Supabase under
**Usage**. That is over 200 resumes of the largest size, and most are much smaller.

## If something goes wrong

- **"Google sign-in isn't turned on in Supabase yet"**: redo the end of step 3.
- **Google says "redirect_uri_mismatch"**: the address in Google's **Authorized redirect
  URIs** isn't exactly the Callback URL from Supabase.
- **You end up signed out on the sign-in page again**: check step 4. The site must be at
  `http://localhost:3000`, not another number.
- **"Sign-in can't be reached right now"**: Supabase pauses free projects after a week
  without use. Open the project in the dashboard and press **Restore**.
- **"Your saved work didn't load"**: step 2 hasn't been run in this project.
- **"Starred formats aren't turned on yet"**: the second file in step 2 hasn't been run.
- **"Keeping track of emails isn't turned on yet"**: the third file in step 2 hasn't been run.
- **"Profiles aren't turned on yet", or new students see no welcome step**: the fifth file in
  step 2 hasn't been run.
- **A professor never sees "Professor profile"**: the fourth file in step 2 hasn't been run, or
  they sign in with another address (see above).
- **You want the site without sign-in again**: empty both values in `.env.local` and
  restart.
