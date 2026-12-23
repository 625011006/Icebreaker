"use client";

import { useState } from "react";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { School, SearchResult } from "@/lib/api";
import { ask, useAnswer } from "@/lib/ask";
import { splitTop } from "@/lib/better-emails";
import { type View, link } from "@/lib/links";
import { useBusy, useOutreach } from "@/lib/outreach";
import { STATUSES, inOrder, isDue, shortDay } from "@/lib/outreach-steps";
import { useSaved } from "@/lib/saved";
import { hasAccounts } from "@/lib/supabase/keys";
import { StarButton } from "./star-button";

/** What one row needs. `note` says why the professor is in the list, `said` is theirs. */
type Row = { id: string; name: string; department: string; note?: string; said?: string; opening?: string };

const TOP = 5;
const PAGE = 50; // how many more professors each press of "Show more" brings
const EVERY = "all"; // a select item can't have an empty value

const go = (view: Partial<View>) => {
  window.location.hash = link(view);
};

/** Everything the list and the page need from one search. */
export function useSearch({ q, school, department, only }: View) {
  const about = JSON.stringify([q, school, department, only]);
  const [more, setMore] = useState({ about, limit: PAGE });
  const limit = more.about === about ? more.limit : PAGE;
  const question = { interest: q, school, department, only, limit };
  const answer = useAnswer<typeof question, SearchResult>("search", question)!;
  const before = answer?.status === "loading" ? answer.before : undefined;
  const sameList =
    before &&
    JSON.stringify([
      before.question.interest,
      before.question.school,
      before.question.department,
      before.question.only,
    ]) === about;
  return {
    status: answer?.status ?? "loading",
    /** Stays while more of the same list is on its way. */
    found:
      answer?.status === "ready" ? answer.data : sameList ? before.data : undefined,
    schools: answer?.status === "ready" ? answer.data.schools : (before?.data.schools ?? []),
    showMore: () => setMore({ about, limit: limit + PAGE }),
    retry: () => void ask("search", question),
  };
}

type Search = ReturnType<typeof useSearch>;

function Rows({ rows, view }: { rows: (Row & { q?: string })[]; view: View }) {
  return (
    <ul>
      {rows.map((row) => {
        const q = row.q ?? view.q;
        const open = row.id === view.p;
        return (
          <li
            key={row.id}
            className={`flex items-center gap-1 border-b pr-2 hover:bg-muted ${
              open ? "bg-muted shadow-[inset_4px_0_0_var(--primary)]" : ""
            }`}
          >
            <a
              href={link({ ...view, q, p: row.id })}
              // On a phone the professor takes the place of the list.
              onClick={() => requestAnimationFrame(() => window.scrollTo(0, 0))}
              aria-current={open ? "true" : undefined}
              className="min-w-0 flex-1 py-3 pl-5"
            >
              <span className="block font-medium">{row.name}</span>
              <span className="block text-sm text-muted-foreground">{row.department}</span>
              {row.said && (
                <span className="line-clamp-2 text-sm break-words text-primary">{row.said}</span>
              )}
              {row.note && (
                <span className="block text-sm text-muted-foreground">{row.note}</span>
              )}
            </a>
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

function Filters({
  view,
  schools,
  counts,
}: {
  view: View;
  schools: School[];
  counts: SearchResult["counts"] | undefined;
}) {
  const shown = view.school
    ? schools.filter((s) => s.name === view.school)
    : schools;
  const value = (picked: string) => (picked === EVERY ? "" : picked);
  return (
    <div className="space-y-2 px-5 pt-4">
      <Select
        value={view.school || EVERY}
        // The chosen department may not exist in the new school, so it is cleared.
        onValueChange={(school) =>
          go({ ...view, school: value(school), department: "" })
        }
      >
        <SelectTrigger aria-label="School" className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={EVERY}>All schools</SelectItem>
          {schools.map((s) => (
            <SelectItem key={s.name} value={s.name}>
              {s.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Select
        value={view.department || EVERY}
        onValueChange={(department) =>
          go({ ...view, department: value(department) })
        }
      >
        <SelectTrigger aria-label="Department" className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={EVERY}>All departments</SelectItem>
          {shown.map((s) => (
            <SelectGroup key={s.name}>
              <SelectLabel>{s.name}</SelectLabel>
              {s.departments.map((d) => (
                <SelectItem key={d} value={d}>
                  {d}
                </SelectItem>
              ))}
            </SelectGroup>
          ))}
        </SelectContent>
      </Select>
      {/* Hidden until a professor has said something, because it would find nobody. */}
      {(view.only !== "" || Boolean(counts?.taking || counts?.opening)) && (
        <Select
          value={view.only || EVERY}
          onValueChange={(only) => go({ ...view, only: value(only) as View["only"] })}
        >
          <SelectTrigger aria-label="Taking students" className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={EVERY}>Taking students or not</SelectItem>
            <SelectItem value="taking">Taking students ({counts?.taking ?? 0})</SelectItem>
            <SelectItem value="opening">With an opening ({counts?.opening ?? 0})</SelectItem>
          </SelectContent>
        </Select>
      )}
    </div>
  );
}

function Heading({ children }: { children: React.ReactNode }) {
  return (
    <h2 className="border-b px-5 pt-5 pb-3 font-display text-lg font-semibold">
      {children}
    </h2>
  );
}

function Results({ view, search }: { view: View; search: Search }) {
  const { found, status } = search;
  const busy = useBusy();
  if (!found)
    return (
      <p role="status" className="px-5 py-6 text-muted-foreground">
        {status === "failed" ? "The list couldn’t be loaded." : "Searching…"}
      </p>
    );
  const rows = found.people.map(({ id, name, department, papers, matched_terms, taking, opening }): Row => ({
    id,
    name,
    department,
    opening,
    said: opening
      ? `Opening: ${opening}`
      : taking === "yes"
        ? "Taking students"
        : taking === "no"
          ? "Not taking students right now"
          : undefined,
    note: [
      matched_terms &&
        (papers?.length
          ? `Mentions ${matched_terms.join(", ")}`
          : "Only the name or department matches"),
      busy.includes(id) && "Several students emailed them this week",
    ]
      .filter(Boolean)
      .join(". "),
  }));
  const showMore = found.listed > rows.length && (
    <div className="px-5 py-4">
      <Button
        variant="outline"
        size="sm"
        className="w-full"
        disabled={status === "loading"}
        onClick={search.showMore}
      >
        {status === "loading"
          ? "Loading…"
          : `Show ${Math.min(PAGE, found.listed - rows.length)} more`}
      </Button>
    </div>
  );
  if (view.only && found.listed === 0)
    return (
      <p className="px-5 py-6 text-muted-foreground">
        {view.only === "taking"
          ? "Nobody here has said that they take students."
          : "Nobody here has posted an opening."}{" "}
        Most professors haven’t filled in their profile yet, so it’s fine to ask the others.{" "}
        <a
          href={link({ ...view, only: "" })}
          className="text-primary underline underline-offset-4"
        >
          Show the others
        </a>
      </p>
    );
  if (found.matching === 0)
    return (
      <>
        <Heading>
          {found.listed} {found.listed === 1 ? "professor" : "professors"}
        </Heading>
        <Rows rows={rows} view={view} />
        {showMore}
      </>
    );
  const { top, rest: below, moved } = splitTop(rows, busy, TOP);
  // An opening shows even when the professor ranks lower, so that students don't miss it.
  const openings = below.filter((row) => row.opening);
  const lower = below.filter((row) => !row.opening);
  const rest = found.matching - TOP - openings.length;
  return (
    <>
      <Heading>
        {found.matching > TOP
          ? `Top ${TOP} matches`
          : `${found.matching} ${found.matching === 1 ? "match" : "matches"}`}
      </Heading>
      <Rows rows={top} view={view} />
      {moved > 0 && (
        <p className="border-b px-5 py-3 text-sm text-muted-foreground">
          {moved === 1 ? "1 closer match is" : `${moved} closer matches are`} listed lower,
          because several students emailed them this week.
        </p>
      )}
      {openings.length > 0 && (
        <>
          <Heading>More matches with an opening</Heading>
          <Rows rows={openings} view={view} />
        </>
      )}
      {rest > 0 && (
        <Accordion type="multiple">
          <AccordionItem value="rest">
            <AccordionTrigger className="px-5 text-sm">
              {rest} lower-ranked {rest === 1 ? "match" : "matches"}
            </AccordionTrigger>
            <AccordionContent className="border-t pb-0">
              <Rows rows={lower} view={view} />
              {showMore}
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      )}
      <p className="px-5 py-4 text-sm text-muted-foreground">
        <a
          href={link({ school: view.school, department: view.department })}
          className="text-primary underline underline-offset-4"
        >
          Browse everyone
        </a>
      </p>
    </>
  );
}

function Saved({ view }: { view: View }) {
  const saved = useSaved();
  if (saved.length === 0)
    return (
      <p className="px-5 py-6 text-muted-foreground">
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
      <p className="px-5 py-4 text-sm text-muted-foreground">
        {hasAccounts
          ? "Saved in your account."
          : "Saved in this browser, on this computer."}
      </p>
    </>
  );
}

function Emailed({ view }: { view: View }) {
  const outreach = useOutreach();
  if (outreach.length === 0)
    return (
      <p className="px-5 py-6 text-muted-foreground">
        No emails yet. After you send one, open the professor and press “Mark as sent”
        under the draft to keep track of it here.
      </p>
    );
  const count = (...statuses: string[]) =>
    outreach.filter((o) => statuses.includes(o.status)).length;
  return (
    <>
      <Heading>Emails you sent</Heading>
      <p className="border-b px-5 py-3 text-sm text-muted-foreground">
        {outreach.length} sent, {count("replied", "meeting")} replied, {count("meeting")} with
        a meeting
      </p>
      <Rows
        view={view}
        rows={inOrder(outreach).map((o) => ({
          ...o,
          note: `${isDue(o) ? "Time to follow up" : STATUSES[o.status]}. Sent ${shortDay(o.sent_on)}.`,
        }))}
      />
      <p className="px-5 py-4 text-sm text-muted-foreground">
        {hasAccounts
          ? "Saved in your account."
          : "Saved in this browser, on this computer."}
      </p>
    </>
  );
}

export function ProfessorList({ view, search }: { view: View; search: Search }) {
  const count = useSaved().length;
  const emailed = useOutreach().length;
  return (
    <Tabs
      value={view.list || "results"}
      onValueChange={(tab) =>
        go({ ...view, list: tab === "saved" || tab === "emailed" ? tab : "" })
      }
      className="gap-0"
    >
      <div className="sticky top-0 z-10 bg-background px-5 pt-4 pb-1">
        <TabsList aria-label="Professor lists" className="w-full">
          <TabsTrigger value="results">
            {view.q ? "Results" : "Everyone"}
          </TabsTrigger>
          <TabsTrigger value="saved">
            {count > 0 ? `Saved (${count})` : "Saved"}
          </TabsTrigger>
          <TabsTrigger value="emailed">
            {emailed > 0 ? `Emailed (${emailed})` : "Emailed"}
          </TabsTrigger>
        </TabsList>
      </div>
      <TabsContent value="results">
        <Filters view={view} schools={search.schools} counts={search.found?.counts} />
        <Results view={view} search={search} />
      </TabsContent>
      <TabsContent value="saved">
        <Saved view={view} />
      </TabsContent>
      <TabsContent value="emailed">
        <Emailed view={view} />
      </TabsContent>
    </Tabs>
  );
}
