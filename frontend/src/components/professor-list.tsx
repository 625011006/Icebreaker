"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { School } from "@/lib/api";
import { type View, link } from "@/lib/links";
import { useSaved } from "@/lib/saved";
import { StarButton } from "./star-button";

/** What one row needs. `note` says why the professor is in the list. */
export type Row = { id: string; name: string; department: string; note?: string };

const TOP = 5;
const TOGGLE = "cursor-pointer px-5 py-4 text-sm font-semibold text-action";
const FILTER =
  "h-9 w-full rounded-md border border-line bg-page px-2 text-sm text-ink";

function Rows({ rows, view }: { rows: (Row & { q?: string })[]; view: View }) {
  return (
    <ul>
      {rows.map((row) => {
        const q = row.q ?? view.q;
        const open = row.id === view.p;
        return (
          <li
            key={row.id}
            className={`flex items-center gap-1 border-b border-line pr-2 hover:bg-panel ${
              open ? "bg-panel shadow-[inset_4px_0_0_var(--action)]" : ""
            }`}
          >
            <Link
              href={link({ ...view, q, p: row.id })}
              aria-current={open ? "true" : undefined}
              className="min-w-0 flex-1 py-3 pl-5"
            >
              <span className="block font-medium">{row.name}</span>
              <span className="block text-sm text-muted">{row.department}</span>
              {row.note && (
                <span className="block text-sm text-muted">{row.note}</span>
              )}
            </Link>
            <StarButton
              professor={{
                id: row.id,
                name: row.name,
                department: row.department,
                q,
              }}
            />
          </li>
        );
      })}
    </ul>
  );
}

function Filters({ view, schools }: { view: View; schools: School[] }) {
  const router = useRouter();
  const shown = view.school
    ? schools.filter((s) => s.name === view.school)
    : schools;
  return (
    <div className="space-y-2 px-5 pt-4">
      <select
        aria-label="School"
        value={view.school}
        className={FILTER}
        // The chosen department may not exist in the new school, so it is cleared.
        onChange={(e) =>
          router.push(link({ ...view, school: e.target.value, department: "" }))
        }
      >
        <option value="">All schools</option>
        {schools.map((s) => (
          <option key={s.name}>{s.name}</option>
        ))}
      </select>
      <select
        aria-label="Department"
        value={view.department}
        className={FILTER}
        onChange={(e) =>
          router.push(link({ ...view, department: e.target.value }))
        }
      >
        <option value="">All departments</option>
        {shown.map((s) => (
          <optgroup key={s.name} label={s.name}>
            {s.departments.map((d) => (
              <option key={d}>{d}</option>
            ))}
          </optgroup>
        ))}
      </select>
    </div>
  );
}

function Heading({ children }: { children: React.ReactNode }) {
  return (
    <h2 className="border-b border-line px-5 pt-5 pb-3 font-display text-lg font-semibold">
      {children}
    </h2>
  );
}

function Results({
  view,
  matches,
  others,
}: {
  view: View;
  matches: Row[];
  others: Row[];
}) {
  if (matches.length === 0)
    return (
      <>
        <Heading>
          {others.length} {others.length === 1 ? "professor" : "professors"}
        </Heading>
        <Rows rows={others} view={view} />
      </>
    );
  const rest = matches.slice(TOP);
  return (
    <>
      <Heading>
        {rest.length > 0
          ? `Top ${TOP} matches`
          : `${matches.length} ${matches.length === 1 ? "match" : "matches"}`}
      </Heading>
      <Rows rows={matches.slice(0, TOP)} view={view} />
      {rest.length > 0 && (
        <details>
          <summary className={TOGGLE}>
            {rest.length} lower-ranked{" "}
            {rest.length === 1 ? "match" : "matches"}
          </summary>
          <Rows rows={rest} view={view} />
        </details>
      )}
      {others.length > 0 && (
        <details>
          <summary className={TOGGLE}>{others.length} without a match</summary>
          <Rows rows={others} view={view} />
        </details>
      )}
    </>
  );
}

function Saved({ view }: { view: View }) {
  const saved = useSaved();
  if (saved.length === 0)
    return (
      <p className="px-5 py-6 text-muted">
        Nobody saved yet. Press the star next to a professor to keep them here
        for later.
      </p>
    );
  return (
    <>
      <Heading>Saved for later</Heading>
      <Rows
        view={view}
        rows={saved.map((s) => ({
          ...s,
          note: s.q ? `For “${s.q}”` : undefined,
        }))}
      />
      <p className="px-5 py-4 text-sm text-muted">
        Saved in this browser, on this computer.
      </p>
    </>
  );
}

export function ProfessorList({
  view,
  schools,
  matches,
  others,
}: {
  view: View;
  schools: School[];
  matches: Row[];
  others: Row[];
}) {
  const count = useSaved().length;
  const tab = (saved: boolean, label: string) => (
    <Link
      href={link({ ...view, saved })}
      aria-current={view.saved === saved ? "page" : undefined}
      className={`flex-1 border-b-2 py-3 text-center text-sm font-semibold ${
        view.saved === saved
          ? "border-action text-action"
          : "border-line text-muted hover:text-ink"
      }`}
    >
      {label}
    </Link>
  );
  return (
    <>
      <nav aria-label="Professor lists" className="sticky top-0 z-10 flex bg-page">
        {tab(false, view.q ? "Results" : "All professors")}
        {tab(true, count > 0 ? `Saved (${count})` : "Saved")}
      </nav>
      {view.saved ? (
        <Saved view={view} />
      ) : (
        <>
          <Filters view={view} schools={schools} />
          <Results view={view} matches={matches} others={others} />
        </>
      )}
    </>
  );
}
