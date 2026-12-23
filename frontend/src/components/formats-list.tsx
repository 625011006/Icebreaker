"use client";

import { XIcon } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { FormatExample } from "@/lib/api";
import { ask, useAnswer } from "@/lib/ask";
import { type View, link } from "@/lib/links";
import { formatTitle, useStarredFormats } from "@/lib/starred-formats";
import { hasAccounts } from "@/lib/supabase/keys";
import { FormatStar } from "./format-star";
import { SearchIsDown } from "./search-is-down";

const EVERYTHING = {}; // the question: there is nothing to choose

const useExamples = () =>
  useAnswer<typeof EVERYTHING, { formats: FormatExample[] }>("formats", EVERYTHING)!;

const about = ({ body, good_for }: FormatExample) =>
  `${body.split(/\s+/).length} words. Good for ${good_for}.`;

type Pick = (name: string) => void;

function Rows({
  formats,
  open,
  onPick,
}: {
  formats: FormatExample[];
  open: string;
  onPick: Pick;
}) {
  return (
    <ul>
      {formats.map((format) => (
        <li
          key={format.name}
          className={`flex items-center gap-1 border-b pr-2 hover:bg-muted ${
            format.name === open ? "bg-muted shadow-[inset_4px_0_0_var(--primary)]" : ""
          }`}
        >
          <button
            type="button"
            onClick={() => onPick(format.name)}
            aria-current={format.name === open ? "true" : undefined}
            className="min-w-0 flex-1 cursor-pointer py-3 pl-5 text-left"
          >
            <span className="block font-medium">{formatTitle(format.name)}</span>
            <span className="block text-sm text-muted-foreground">{about(format)}</span>
          </button>
          <FormatStar name={format.name} />
        </li>
      ))}
    </ul>
  );
}

/** Every email format, in the place of the professor list. */
export function FormatsList({ view, onPick }: { view: View; onPick: Pick }) {
  const answer = useExamples();
  const names = useStarredFormats();
  const [tab, setTab] = useState("all");
  const all = answer.status === "ready" ? answer.data.formats : [];
  // A format that was renamed or removed since it was starred is left out.
  const starred = names.flatMap((name) => all.find((f) => f.name === name) ?? []);
  const open = view.p ? "" : view.format;

  return (
    <Tabs value={tab} onValueChange={setTab} className="gap-0">
      <div className="sticky top-0 z-10 bg-background px-5 pt-4 pb-1">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-display text-lg font-semibold">Email formats</h2>
          <Button asChild variant="ghost" size="sm" className="-mr-3 text-muted-foreground">
            <a href={link({ ...view, formats: false })}>
              <XIcon />
              Close<span className="sr-only"> email formats</span>
            </a>
          </Button>
        </div>
        <TabsList aria-label="Email formats" className="w-full">
          <TabsTrigger value="all">All formats</TabsTrigger>
          <TabsTrigger value="starred">
            {starred.length > 0 ? `Starred (${starred.length})` : "Starred"}
          </TabsTrigger>
        </TabsList>
      </div>
      <p className="border-b px-5 py-3 text-sm text-muted-foreground">
        {view.p ? "Pick one to use it in your draft." : "Pick one to see an example."} New
        drafts start in one you starred.
      </p>
      {answer.status === "loading" ? (
        <p role="status" className="px-5 py-6 text-muted-foreground">
          Loading the formats…
        </p>
      ) : answer.status !== "ready" ? (
        <div className="p-5">
          <SearchIsDown retry={() => void ask("formats", EVERYTHING)} />
        </div>
      ) : (
        <>
          <TabsContent value="all">
            <Rows formats={all} open={open} onPick={onPick} />
          </TabsContent>
          <TabsContent value="starred">
            {starred.length === 0 ? (
              <p className="px-5 py-6 text-muted-foreground">
                No starred formats yet. Press the star next to a format to keep it here.
                Until then, each draft starts in a random one.
              </p>
            ) : (
              <>
                <Rows formats={starred} open={open} onPick={onPick} />
                <p className="px-5 py-4 text-sm text-muted-foreground">
                  {hasAccounts
                    ? "Saved in your account."
                    : "Saved in this browser, on this computer."}
                </p>
              </>
            )}
          </TabsContent>
        </>
      )}
    </Tabs>
  );
}

/** One format as a whole email, for when no professor is open. */
export function Example({ name }: { name: string }) {
  const answer = useExamples();
  const format =
    answer.status === "ready" ? answer.data.formats.find((f) => f.name === name) : undefined;
  if (!format)
    return (
      <p className="hidden max-w-md text-lg text-muted-foreground lg:block">
        Pick a format on the right to see an example email.
      </p>
    );
  return (
    <article>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <h1 className="font-display text-3xl font-bold tracking-tight">
          {formatTitle(format.name)}
        </h1>
        <FormatStar withLabel name={format.name} />
      </div>
      <p className="mt-2 text-muted-foreground">{about(format)}</p>
      <div className="mt-6 rounded-md bg-muted p-5 leading-relaxed">
        <p className="font-semibold">{format.subject}</p>
        <p className="mt-3 whitespace-pre-wrap">{format.body}</p>
      </div>
      <p className="mt-3 text-sm text-muted-foreground">
        This example uses a made-up professor and paper. Open a professor to get a draft
        about their own work.
      </p>
    </article>
  );
}
