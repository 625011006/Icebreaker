"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { type Answer, ask } from "@/lib/ask";
import { type Claim, LONGEST, type Listing, saveClaim } from "@/lib/claim";
import { link } from "@/lib/links";
import { Notice } from "./notice";
import { SearchIsDown } from "./search-is-down";

const UNSAID = "unsaid"; // a select item can't have an empty value
export const MINE = {}; // the question: the server knows who is asking

type TextField = keyof typeof LONGEST;

/** Where a professor says how students see them. */
export function ProfilePage({
  answer,
  signedInAs,
  onSaved,
}: {
  answer: Answer<unknown, Listing> | null;
  signedInAs: string;
  onSaved: () => void;
}) {
  // The form stays as it is while the listing is loaded again after a save.
  const listing =
    answer?.status === "ready"
      ? answer.data
      : answer?.status === "loading"
        ? answer.before?.data
        : undefined;
  if (answer?.status === "failed")
    return <SearchIsDown retry={() => void ask("listing", MINE)} />;
  if (!listing)
    return (
      <p role="status" className="text-lg text-muted-foreground">
        Looking for your profile…
      </p>
    );
  if (!listing.person)
    return (
      <Notice title="No professor is listed with your address">
        {signedInAs
          ? `You’re signed in as ${signedInAs}. `
          : ""}
        Sign in with the address UCI lists for you. If you are listed under an alias,
        such as my.name@uci.edu, ask the person who runs IceBreaker to connect it.
      </Notice>
    );
  return <Form listing={listing} onSaved={onSaved} />;
}

function Form({ listing, onSaved }: { listing: Listing; onSaved: () => void }) {
  const { person, email, claim } = listing;
  const [fields, setFields] = useState<Claim>(() => ({
    hidden: claim?.hidden ?? false,
    taking: claim?.taking ?? "",
    title: claim?.title ?? "",
    about: claim?.about ?? "",
    looking_for: claim?.looking_for ?? "",
    contact: claim?.contact ?? "",
    opening: claim?.opening ?? "",
    correction: claim?.correction ?? "",
  }));
  const [state, setState] = useState<"" | "saving" | "saved" | "failed">("");

  function change(part: Partial<Claim>) {
    setFields({ ...fields, ...part });
    setState("");
  }

  async function save(next: Claim) {
    setFields(next);
    setState("saving");
    const saved = await saveClaim(email, next).catch(() => false);
    // If hiding failed, the page must not say that they are hidden.
    if (!saved) setFields(fields);
    setState(saved ? "saved" : "failed");
    if (saved) onSaved();
  }

  const text = (name: TextField, label: string, hint: string, rows = 0) => (
    <div className="space-y-2">
      <Label htmlFor={name}>{label}</Label>
      <p id={`${name}-hint`} className="text-sm text-muted-foreground">
        {hint}
      </p>
      {rows ? (
        <Textarea
          id={name}
          rows={rows}
          maxLength={LONGEST[name]}
          aria-describedby={`${name}-hint`}
          value={fields[name]}
          onChange={(event) => change({ [name]: event.target.value })}
        />
      ) : (
        <Input
          id={name}
          maxLength={LONGEST[name]}
          aria-describedby={`${name}-hint`}
          value={fields[name]}
          onChange={(event) => change({ [name]: event.target.value })}
        />
      )}
    </div>
  );

  return (
    <article className="max-w-xl">
      <h1 className="font-display text-3xl font-bold tracking-tight">
        Your professor profile
      </h1>
      <p className="mt-2 text-muted-foreground">
        You are listed as {person!.name}, {person!.department}. Everything here is
        optional, and students see it when they open your profile.
      </p>
      {fields.hidden ? (
        <p className="mt-6 rounded-lg border bg-card p-5">
          <strong className="block font-semibold">Your profile is hidden</strong>
          Students can’t find you here.
        </p>
      ) : (
        <p className="mt-3">
          <a
            href={link({ p: person!.id })}
            className="text-primary underline underline-offset-4"
          >
            See it as students do
          </a>
        </p>
      )}
      <form
        className="mt-8 space-y-8"
        onSubmit={(event) => {
          event.preventDefault();
          void save(fields);
        }}
      >
        <div className="space-y-2">
          <Label htmlFor="taking">Are you taking undergraduates?</Label>
          <Select
            value={fields.taking || UNSAID}
            onValueChange={(value) =>
              change({ taking: value === UNSAID ? "" : (value as Claim["taking"]) })
            }
          >
            <SelectTrigger id="taking" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="yes">Yes</SelectItem>
              <SelectItem value="no">Not right now</SelectItem>
              <SelectItem value={UNSAID}>I’d rather not say</SelectItem>
            </SelectContent>
          </Select>
        </div>
        {text(
          "opening",
          "Opening",
          "Students whose search matches your research see this in their results, for 90 days after you save. For example: two students for spring, Python helpful.",
          2,
        )}
        {text("looking_for", "What you look for in a student", "Skills, courses or hours a week.", 3)}
        {text("contact", "How to contact you", "For example: email me a CV, or come to office hours.", 2)}
        {text("about", "Your research, in your own words", "A few sentences a sophomore would follow.", 4)}
        {text("title", "Title", `Leave this empty to keep “${person!.title || "no title"}”.`)}
        {text(
          "correction",
          "Is anything else wrong?",
          "A misspelled name, or papers that aren’t yours. Only the person who runs IceBreaker sees this.",
          2,
        )}
        <div className="flex flex-wrap items-center gap-3">
          <Button disabled={state === "saving"}>
            {state === "saving" ? "Saving…" : "Save"}
          </Button>
          <Button
            type="button"
            variant="ghost"
            disabled={state === "saving"}
            onClick={() => void save({ ...fields, hidden: !fields.hidden })}
          >
            {fields.hidden ? "Show my profile again" : "Hide me from students"}
          </Button>
          <p role="status" className={state === "failed" ? "text-destructive" : ""}>
            {state === "saved" && "Saved."}
            {state === "failed" &&
              "That wasn’t saved. Check your connection and try again."}
          </p>
        </div>
      </form>
    </article>
  );
}
