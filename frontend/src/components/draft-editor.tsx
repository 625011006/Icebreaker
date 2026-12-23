"use client";

import { CopyIcon, InfoIcon, ShuffleIcon } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { FormatStar } from "@/components/format-star";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useAccount } from "@/lib/account";
import type { Draft, Format } from "@/lib/api";
import {
  type SavedDraft,
  type Text,
  readBrowserDraft,
} from "@/lib/browser-storage";
import { hasPersonalLine } from "@/lib/better-emails";
import { saveDraft } from "@/lib/drafts";
import { link } from "@/lib/links";
import { useOutreach } from "@/lib/outreach";
import { useSaved } from "@/lib/saved";
import { formatTitle, useStarredFormats } from "@/lib/starred-formats";
import { type StudentProfile, fillBlanks } from "@/lib/student-profile";
import { hasAccounts } from "@/lib/supabase/keys";

/** The blanks a draft leaves, such as "[your name]". They are listed by their first word
 * because paper titles have brackets too. The same list is in backend/draft/email_draft.py. */
const BLANK = /\[(?:your|year|major|relevant|skills|Add)\b[^\]]*\]/g;

const same = (a: Text, b: Text) => a.subject === b.subject && a.body === b.body;

/** The email with the student's name, year and major in it. */
const filled = <T extends Text>(email: T, profile: StudentProfile | null): T => ({
  ...email,
  subject: fillBlanks(email.subject, profile),
  body: fillBlanks(email.body, profile),
});

const asDraft = ({ subject, body }: Format) => {
  const text = { subject, body };
  return { text, original: text };
};

const noChanges = () => () => {};

type Props = {
  professorId: string;
  storageKey: string;
  draft: Draft;
  /** The address of the page with every email format. */
  formatsLink: string;
  /** The format last picked in the list of formats. A new object for each click. */
  picked: Picked | null;
};

export type Picked = { name: string };

export function DraftEditor(props: Props) {
  // The server can't see saved edits, so the editor starts over once they are known.
  const inBrowser = useSyncExternalStore(
    noChanges,
    () => true,
    () => false,
  );
  const account = useAccount();
  const ready = hasAccounts ? account.status === "ready" : inBrowser;
  const stored = !ready
    ? null
    : hasAccounts
      ? (account.drafts.get(props.storageKey) ?? null)
      : readBrowserDraft(props.storageKey);
  return <Editor key={String(ready)} {...props} ready={ready} stored={stored} profile={account.profile} hasProfiles={account.hasProfiles} />;
}

function Editor({
  professorId,
  storageKey,
  draft,
  formatsLink,
  picked,
  ready,
  stored,
  profile,
  hasProfiles,
}: Props & {
  /** Whether what the student saved has been read. */
  ready: boolean;
  stored: SavedDraft | null;
  profile: StudentProfile | null;
  hasProfiles: boolean;
}) {
  const starredFormats = useStarredFormats();
  // The server shuffles the formats each time it is asked, even while this professor
  // stays open. So the order from the first time is kept, with the starred ones first.
  const [formats] = useState<Format[]>(() => {
    const isStarred = (f: Format) => starredFormats.includes(f.name);
    return [
      ...draft.formats.filter(isStarred),
      ...draft.formats.filter((f) => !isStarred(f)),
    ].map((f) => filled(f, profile));
  });
  const [{ text, original }, setDraft] = useState(() =>
    stored
      ? {
          text: { subject: stored.subject, body: stored.body },
          original: stored.original ?? formats[0],
        }
      : asDraft(formats[0]),
  );
  /** The format that waits for a yes, because it would replace the student's edits. */
  const [waiting, setWaiting] = useState<Format | null>(null);
  const [status, setStatus] = useState("");
  const [copied, setCopied] = useState(false); // the email, at least once
  const bodyRef = useRef<HTMLTextAreaElement>(null);

  const edited = !same(text, original);
  // Unknown when the draft was saved before its format or the paper's data changed.
  // One saved before the student filled in their profile still has its blanks.
  const current = formats.find(
    (f) => same(f, original) || same(f, filled(original, profile)),
  );

  // A professor who is saved or was emailed keeps the same email, even without edits.
  const starred = useSaved().some((s) => s.id === professorId);
  const emailed = useOutreach().some((o) => o.id === professorId);
  useEffect(() => {
    // Before `ready`, the stored draft hasn't been read and must not be replaced.
    if (!ready) return;
    if (starred || emailed || edited) saveDraft(storageKey, { ...text, original });
    else saveDraft(storageKey, null);
  }, [ready, starred, emailed, edited, storageKey, text, original]);

  // Where each blank left in the email starts and ends. "[your name]" is there twice.
  const blanks = [...text.body.matchAll(BLANK)].map(
    (blank): [number, number] => [blank.index, blank.index + blank[0].length],
  );

  function change(next: Text) {
    setDraft({ text: next, original });
    setStatus("");
  }

  function undo() {
    setDraft({ text: original, original });
    setStatus("");
  }

  const another = () =>
    formats[(current ? formats.indexOf(current) + 1 : 0) % formats.length];

  function apply(format: Format) {
    setDraft(asDraft(format));
    setStatus("New format");
  }

  function switchTo(format: Format) {
    if (edited) setWaiting(format);
    else apply(format);
  }

  // A pick from before this draft was opened was meant for another one.
  const [seen, setSeen] = useState(picked);
  if (picked !== seen) {
    setSeen(picked);
    const format = formats.find((f) => f.name === picked?.name);
    if (format && format !== current) switchTo(format);
  }

  function goToBlank() {
    const box = bodyRef.current;
    if (!box) return;
    // The nearest blank after the cursor, or the first one again.
    const [start, end] =
      blanks.find(([from]) => from >= box.selectionEnd) ?? blanks[0];
    box.focus();
    box.setSelectionRange(start, end);
  }

  async function copy(what: string, value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setStatus(`${what} copied`);
      if (what === "Email") setCopied(true);
    } catch {
      setStatus("Your browser blocked copying. Select the text and copy it.");
    }
  }

  // Shown once they copy the email, and gone as soon as they have done it.
  const todo = copied
    ? [
        blanks.length > 0 &&
          `fill in the ${blanks.length === 1 ? "blank" : `${blanks.length} blanks`}`,
        !hasPersonalLine(original.body, text.body) &&
          "add a sentence only you could write, such as a class or project that led you here",
      ].filter((part) => part !== false)
    : [];

  const copyButton = (what: string, value: string) => (
    <Button
      type="button"
      variant="ghost"
      size="sm"
      onClick={() => copy(what, value)}
      className="-mr-3 text-primary"
    >
      <CopyIcon />
      Copy<span className="sr-only"> {what.toLowerCase()}</span>
    </Button>
  );

  const items = (list: Format[]) =>
    list.map(({ name }) => (
      <SelectItem key={name} value={name}>
        {formatTitle(name)}
      </SelectItem>
    ));
  const byName = [...formats].sort((a, b) => a.name.localeCompare(b.name));
  const starredItems = byName.filter((f) => starredFormats.includes(f.name));
  const otherItems = byName.filter((f) => !starredFormats.includes(f.name));

  return (
    <section aria-labelledby="draft-heading" className="min-w-0">
      <h2 id="draft-heading" className="font-display text-2xl font-bold">
        Your draft
      </h2>
      <p className="mt-1 text-muted-foreground">
        Change anything you like. IceBreaker never sends it. When it sounds like
        you, copy it into your own email.
      </p>

      {draft.warning && (
        <Alert role="note" className="mt-4">
          <InfoIcon />
          <AlertDescription className="text-foreground">
            {draft.warning}
          </AlertDescription>
        </Alert>
      )}

      <div className="mt-6">
        <Label htmlFor="format" className="mb-2">
          Format
        </Label>
        <div className="flex flex-wrap items-center gap-2">
          <Select
            value={current?.name ?? ""}
            disabled={!ready}
            onValueChange={(name) => {
              const picked = formats.find((f) => f.name === name);
              if (picked) switchTo(picked);
            }}
          >
            <SelectTrigger id="format" className="min-w-0 flex-1 sm:max-w-72">
              <SelectValue placeholder="Pick a format" />
            </SelectTrigger>
            <SelectContent>
              {starredItems.length > 0 && (
                <SelectGroup>
                  <SelectLabel>Your starred formats</SelectLabel>
                  {items(starredItems)}
                </SelectGroup>
              )}
              <SelectGroup>
                <SelectLabel>
                  {starredItems.length > 0 ? "Other formats" : "All formats"}
                </SelectLabel>
                {items(otherItems)}
              </SelectGroup>
            </SelectContent>
          </Select>
          {current && <FormatStar withLabel name={current.name} />}
        </div>
        <p className="mt-2 text-sm text-muted-foreground">
          {starredItems.length > 0
            ? "New drafts start in one of your starred formats."
            : "Star a format you like, and new drafts will start in it."}{" "}
          <a href={formatsLink} className="text-primary underline underline-offset-4">
            See all formats
          </a>
        </p>
      </div>

      <div className="mt-6 space-y-5">
        <div>
          <div className="flex h-8 items-center justify-between">
            <span className="text-sm font-semibold">To</span>
            {draft.to && copyButton("Address", draft.to)}
          </div>
          <p className="break-words">
            {draft.to || "We have no email address for this professor."}
          </p>
        </div>
        <div>
          <div className="mb-1 flex h-8 items-center justify-between">
            <Label htmlFor="subject">Subject</Label>
            {copyButton("Subject", text.subject)}
          </div>
          <Input
            id="subject"
            value={text.subject}
            // Typing before the account has loaded would be lost.
            readOnly={hasAccounts && !ready}
            onChange={(e) => change({ ...text, subject: e.target.value })}
          />
        </div>
        <div>
          <Label htmlFor="body" className="mb-3">
            Email
          </Label>
          <Textarea
            id="body"
            ref={bodyRef}
            rows={18}
            value={text.body}
            readOnly={hasAccounts && !ready}
            onChange={(e) => change({ ...text, body: e.target.value })}
            className="min-h-80 leading-relaxed"
          />
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button type="button" onClick={() => copy("Email", text.body)}>
          <CopyIcon />
          Copy email
        </Button>
        {blanks.length > 0 && (
          <Button type="button" variant="outline" onClick={goToBlank}>
            Go to next blank ({blanks.length} left)
          </Button>
        )}
        <Button type="button" variant="outline" onClick={() => switchTo(another())}>
          <ShuffleIcon />
          Try another format
        </Button>
        {edited && (
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button
                type="button"
                variant="ghost"
                className="text-muted-foreground"
              >
                Undo all my edits
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Undo all your edits?</AlertDialogTitle>
                <AlertDialogDescription>
                  This brings back the original draft. You can’t get your edits
                  back afterwards.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Keep my edits</AlertDialogCancel>
                <AlertDialogAction onClick={undo}>
                  Undo all my edits
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        )}
        <AlertDialog
          open={waiting !== null}
          onOpenChange={(open) => !open && setWaiting(null)}
        >
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Replace your edits?</AlertDialogTitle>
              <AlertDialogDescription>
                A new format replaces the whole email. You can’t get your edits back
                afterwards.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Keep my edits</AlertDialogCancel>
              <AlertDialogAction onClick={() => waiting && apply(waiting)}>
                Use the new format
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
        <span role="status" className="px-2 text-muted-foreground">
          {status}
        </span>
      </div>
      {hasProfiles && /\[(year|major)\]/.test(text.body) && profile?.fill_drafts !== false && (
        <p className="mt-3 text-sm text-muted-foreground">
          Tired of filling in your name, year and major?{" "}
          <a href={link({ me: true })} className="text-primary underline underline-offset-4">
            Add them to your profile
          </a>{" "}
          and new drafts will have them.
        </p>
      )}
      {todo.length > 0 && (
        <Alert role="status" className="mt-4 p-5">
          <AlertTitle>Before you send it</AlertTitle>
          <AlertDescription>
            {`${todo.join(", and ")}. `.replace(/^./, (first) => first.toUpperCase())}
            Professors can tell a template from a personal email. Then copy it again.
          </AlertDescription>
        </Alert>
      )}
    </section>
  );
}
