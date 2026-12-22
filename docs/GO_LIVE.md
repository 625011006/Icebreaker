# Put the website online

The site runs on Vercel's free plan. It starts **closed**, so only you can open it. You
test it, and then let students in with one command. Nobody ever asks you to send a
password or key to anyone.

**Before you start:** finish [SUPABASE_SETUP.md](SUPABASE_SETUP.md), so that signing in
works on your own computer.

## Go online the first time (about 15 minutes)

1. **Make a Vercel account** at https://vercel.com/signup. Choose **Hobby**, the free
   plan for personal, non-commercial projects. Skip any offer of a Pro trial. You
   don't need to import the project from GitHub. If you already did, that's fine: step 3
   uses that project if it is called `icebreaker`.

2. **Add the daily visit to Supabase.** Free Supabase projects pause after a quiet week,
   and nobody can sign in while they do. In Supabase, open **SQL Editor**, paste in all of
   [this file](../supabase/migrations/20261222230000_keep_awake.sql) and press **Run**.
   Run it once only.

3. **Send the site to Vercel.** In Terminal:

   ```
   cd ~/IceBreaker && git switch main && git pull && python3 go_live.py
   ```

   The first time, it opens Vercel's sign-in page. If you have no project called
   `icebreaker` yet, it also asks for a name, such as `icebreaker-uci`. It takes a few
   minutes.

4. **Find the address.** Open https://vercel.com/dashboard, open the project and look
   under **Domains**. It looks like `https://icebreaker-uci.vercel.app`. In the next step,
   use your own address in its place.

5. **Tell Supabase the address.** Open **Authentication**, then **URL Configuration**.
   - Change **Site URL** to `https://icebreaker-uci.vercel.app`.
   - Under **Redirect URLs**, add `https://icebreaker-uci.vercel.app/**` with both stars.
     Keep the `localhost` one, so the site still works on your computer.

6. **Tell Google.** Open https://console.cloud.google.com/auth/overview.
   - Under **Clients**, open yours. Add `https://icebreaker-uci.vercel.app` to
     **Authorized JavaScript origins**. Leave the redirect address as it is.
   - Under **Audience**, press **Publish app** if it says "Testing".

## Test it, then let students in

Open the address in the browser where you are signed in to Vercel. Sign in with Google,
search, open a draft, star someone, reload, and try it on your phone too (sign in to
Vercel there first). Then open the address in a private window: it should ask for a
Vercel account, not show the site.

Happy with it? This lets in anyone who has the address:

```
cd ~/IceBreaker && python3 go_live.py --open
```

To close it again: `python3 go_live.py --close`.

## Update the site or the professors

When there is new code, or new files in `data/`, run the same command again. It sends
both, and the site stays open or closed as it was:

```
cd ~/IceBreaker && python3 go_live.py
```

Changes on GitHub don't update the site by themselves. The professors aren't on GitHub, so
a copy made from there would be missing them. `vercel.json` turns that off.

## What it costs

Nothing. Vercel's free plan [doesn't bill you](https://vercel.com/docs/plans/hobby) for
going over its limits. It pauses the site instead, for up to 30 days. You can follow the
use under **Usage** in Vercel.

- The professors may take up 100 MB. 340 take 13 MB, and 1,700 took 56 MB in a test.
- Selling something, showing ads or taking payment isn't allowed on the free plan.
- Vercel calls the feature that runs the website and the search engine side by side
  [a beta](https://vercel.com/docs/services), so it may still change.

## If something goes wrong

- **You end up on localhost, or signed out, after Google:** check step 5.
- **"Search isn't working right now":** in Vercel, open the project, then **Logs**.
- **Supabase emails that it will pause the project:** open the project there once. Then
  check in Vercel, under **Observability**, **Schedules**, **Cron Jobs**, that the visits run.
- **The new version is worse:** in Vercel, open the project and use **Instant Rollback**.
