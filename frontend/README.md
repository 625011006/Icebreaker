# frontend

The student-facing web app.
Next.js (App Router) + TypeScript + Tailwind, reading the generated
`data/professors_summarized.json` and letting a student onboard, see matched
professors, edit a drafted email, and send it via `mailto:`.
See [../docs/PROJECT_GUIDE.md](../docs/PROJECT_GUIDE.md) for the overall plan
and how this connects to the backend pipeline.

For an MVP covering one school, this reads the JSON data file directly - no
database needed yet.

## Getting started

```bash
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).
