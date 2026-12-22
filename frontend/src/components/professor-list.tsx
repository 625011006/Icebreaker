"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { School } from "@/lib/api";
import { type View, link } from "@/lib/links";
import { useSaved } from "@/lib/saved";
import { hasAccounts } from "@/lib/supabase/keys";
import { StarButton } from "./star-button";

/** What one row needs. `note` says why the professor is in the list. */
export type Row = { id: string; name: string; department: string; note?: string };

const TOP = 5;
const EVERY = "all"; // a select item can't have an empty value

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
            <Link
              href={link({ ...view, q, p: row.id })}
              aria-current={open ? "true" : undefined}
              className="min-w-0 flex-1 py-3 pl-5"
            >
              <span className="block font-medium">{row.name}</span>
              <span className="block text-sm text-muted-foreground">{row.department}</span>
              {row.note && (
                <span className="block text-sm text-muted-foreground">{row.note}</span>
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
  const value = (picked: string) => (picked === EVERY ? "" : picked);
  return (
    <div className="space-y-2 px-5 pt-4">
      <Select
        value={view.school || EVERY}
        // The chosen department may not exist in the new school, so it is cleared.
        onValueChange={(school) =>
          router.push(link({ ...view, school: value(school), department: "" }))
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
          router.push(link({ ...view, department: value(department) }))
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
      <Accordion type="multiple">
        {rest.length > 0 && (
          <AccordionItem value="rest">
            <AccordionTrigger className="px-5 text-sm">
              {rest.length} lower-ranked{" "}
              {rest.length === 1 ? "match" : "matches"}
            </AccordionTrigger>
            <AccordionContent className="border-t pb-0">
              <Rows rows={rest} view={view} />
            </AccordionContent>
          </AccordionItem>
        )}
        {others.length > 0 && (
          <AccordionItem value="others">
            <AccordionTrigger className="px-5 text-sm">
              {others.length} without a match
            </AccordionTrigger>
            <AccordionContent className="border-t pb-0">
              <Rows rows={others} view={view} />
            </AccordionContent>
          </AccordionItem>
        )}
      </Accordion>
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
  const router = useRouter();
  const count = useSaved().length;
  return (
    <Tabs
      value={view.saved ? "saved" : "results"}
      onValueChange={(tab) =>
        router.push(link({ ...view, saved: tab === "saved" }))
      }
      className="gap-0"
    >
      <div className="sticky top-0 z-10 bg-background px-5 pt-4 pb-1">
        <TabsList aria-label="Professor lists" className="w-full">
          <TabsTrigger value="results">
            {view.q ? "Results" : "All professors"}
          </TabsTrigger>
          <TabsTrigger value="saved">
            {count > 0 ? `Saved (${count})` : "Saved"}
          </TabsTrigger>
        </TabsList>
      </div>
      <TabsContent value="results">
        <Filters view={view} schools={schools} />
        <Results view={view} matches={matches} others={others} />
      </TabsContent>
      <TabsContent value="saved">
        <Saved view={view} />
      </TabsContent>
    </Tabs>
  );
}
