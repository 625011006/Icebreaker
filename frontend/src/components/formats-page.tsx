"use client";

import { useState } from "react";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { Format } from "@/lib/api";
import { ask, useAnswer } from "@/lib/ask";
import { formatTitle, useStarredFormats } from "@/lib/starred-formats";
import { hasAccounts } from "@/lib/supabase/keys";
import { FormatStar } from "./format-star";
import { SearchIsDown } from "./search-is-down";

const EVERYTHING = {}; // the question: there is nothing to choose

function Rows({ formats }: { formats: Format[] }) {
  return (
    <Accordion type="multiple">
      {formats.map(({ name, subject, body }) => (
        <AccordionItem key={name} value={name} className="relative">
          <AccordionTrigger className="pr-14">
            <span>
              <span className="block">{formatTitle(name)}</span>
              <span className="block text-sm font-normal text-muted-foreground">
                {body.split(/\s+/).length} words
              </span>
            </span>
          </AccordionTrigger>
          {/* Beside the row's button, because a button can't hold another one. */}
          <div className="absolute top-3 right-0">
            <FormatStar name={name} />
          </div>
          <AccordionContent>
            <div className="rounded-md bg-muted p-4 leading-relaxed">
              <p className="font-semibold">{subject}</p>
              <p className="mt-3 whitespace-pre-wrap">{body}</p>
            </div>
          </AccordionContent>
        </AccordionItem>
      ))}
    </Accordion>
  );
}

/** Every email format with an example, and the ones the student starred. */
export function FormatsPage() {
  const answer = useAnswer<typeof EVERYTHING, { formats: Format[] }>("formats", EVERYTHING)!;
  const names = useStarredFormats();
  const [tab, setTab] = useState("all");

  if (answer.status === "loading")
    return (
      <p role="status" className="text-lg text-muted-foreground">
        Loading the formats…
      </p>
    );
  if (answer.status !== "ready")
    return <SearchIsDown retry={() => void ask("formats", EVERYTHING)} />;

  const all = answer.data.formats;
  // A format that was renamed or removed since it was starred is left out.
  const starred = names.flatMap((name) => all.find((f) => f.name === name) ?? []);
  return (
    <section aria-labelledby="formats-heading">
      <h1 id="formats-heading" className="font-display text-3xl font-bold tracking-tight">
        Email formats
      </h1>
      <p className="mt-2 max-w-prose text-muted-foreground">
        Star the ones that sound like you. New drafts then start in one of your starred
        formats. The examples use a made-up professor and paper.
      </p>
      <Tabs value={tab} onValueChange={setTab} className="mt-6">
        <TabsList aria-label="Email formats">
          <TabsTrigger value="all">All {all.length}</TabsTrigger>
          <TabsTrigger value="starred">
            {starred.length > 0 ? `Starred (${starred.length})` : "Starred"}
          </TabsTrigger>
        </TabsList>
        <TabsContent value="all">
          <Rows formats={all} />
        </TabsContent>
        <TabsContent value="starred">
          {starred.length === 0 ? (
            <p className="py-6 text-muted-foreground">
              No starred formats yet. Press the star next to a format to keep it here.
              Until then, each draft starts in a random one.
            </p>
          ) : (
            <>
              <Rows formats={starred} />
              <p className="py-4 text-sm text-muted-foreground">
                {hasAccounts
                  ? "Saved in your account."
                  : "Saved in this browser, on this computer."}
              </p>
            </>
          )}
        </TabsContent>
      </Tabs>
    </section>
  );
}
