# frontend

The student-facing website: Next.js (App Router), TypeScript and Tailwind.
A student says what they want to research, sees the professors whose papers match,
and edits a draft email. Nothing here sends email.

Run it from the repo root. This starts the Python side and the website together:

```bash
python3 start.py
```

## How it fits together

The website does no matching of its own. Its server asks `backend/api/server.py`,
which uses `backend/match` and `backend/draft`. The browser never calls Python.

- `src/app/page.tsx` - the one page: search and the open professor on the left, the list on the right
- `src/components/professor-list.tsx` - the list, its filters and the saved professors
- `src/components/professor-panel.tsx` - one professor and the draft
- `src/lib/saved.ts` - starred professors. They are kept in the student's own browser.
- `src/components/draft-editor.tsx` - the editor. Edits are kept in the student's own browser.
- `src/lib/api.ts` - the calls to Python and the shape of the answers

To run the two halves in separate Terminal windows, use `python3 -m backend.api.server`
in the repo root and `npm run dev` here.
