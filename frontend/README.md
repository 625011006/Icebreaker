# frontend

The student-facing website: Next.js (App Router), TypeScript, Tailwind and shadcn/ui.
A student says what they want to research, sees the professors whose papers match,
and edits a draft email. Nothing here sends email.

Run it from the repo root. This starts the Python side and the website together:

```bash
python3 start.py
```

## How it fits together

The website does no matching of its own. Its server asks `backend/api/server.py`,
which uses `backend/match` and `backend/draft`. The browser never calls Python.

- `src/components/home.tsx` - the one page: search and the open professor on the left, the list on the right
- `src/lib/links.ts` - what the page shows, kept behind the `#` in the address so that searches reach no server's logs
- `src/lib/ask.ts` and `src/app/api/[what]/route.ts` - the page's questions, and the server's part of answering them
- `src/components/professor-list.tsx` - the list, its filters and the saved professors
- `src/components/professor-panel.tsx` - one professor and the draft
- `src/components/profile-page.tsx`, `src/lib/claim.ts` and `src/lib/profiles.ts` - what professors say about themselves: the form, saving it, and adding it to what students see
- `src/lib/saved.ts` and `src/lib/drafts.ts` - starred professors and edited drafts
- `src/components/draft-editor.tsx` - the editor
- `src/components/formats-list.tsx` and `src/lib/starred-formats.ts` - the email formats, which take the place of the professor list, and the starred ones
- `src/components/outreach-tracker.tsx` and `src/lib/outreach.ts` - emails marked as sent, and the reminder to follow up
- `src/lib/better-emails.ts` - moves professors with many emails this week out of the top 5, and checks for a personal line
- `src/lib/api.ts` - the calls to Python and the shape of the answers

## Buttons, menus and other building blocks

They are [shadcn/ui](https://ui.shadcn.com) components in `src/components/ui`. The
files are part of this project, so edit them freely. Use them before writing a new
button or menu, and add another one with, for example:

```bash
npx shadcn@latest add card
```

Colours are in `src/app/globals.css` under shadcn's names, such as `primary` and
`muted-foreground`. `marker` is ours: the yellow behind the student's own words. `school` and
`school-accent` are too: the logo's blue and gold. For another school, change them there
and in `src/app/icon.svg` and `favicon.ico`, the picture in the browser tab.

The first components were written by hand to match shadcn's "new-york" style, because
its download site couldn't be reached at the time. `npx shadcn@latest add button --diff`
compares one with the official version.

## Accounts

Sign-in is off until `.env.local` has the two Supabase settings
([setup steps](../docs/SUPABASE_SETUP.md)). Without them, stars and drafts stay in the
browser (`src/lib/browser-storage.ts`). With them, everyone must sign in with Google:

- `src/proxy.ts` renews the session, and `src/app/page.tsx` shows the sign-in page to
  anyone who isn't signed in
- `src/app/auth/callback/route.ts` - where Google sends students back to
- `src/lib/account.ts` - loads and saves the student's stars and drafts, and counts use
- `src/components/what-is-kept.tsx` - what students are told is recorded
- `../supabase/migrations/` - the tables, and the rules for who can see what

`npm test` runs the tests here. The database rules have their own:
`python3 -m unittest backend.db.tests.test_accounts` in the repo root (needs PostgreSQL).

To run the two halves in separate Terminal windows, use `python3 -m backend.api.server`
in the repo root and `npm run dev` here.
