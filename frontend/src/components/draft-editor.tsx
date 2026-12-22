"use client";

import { CopyIcon, InfoIcon, ShuffleIcon } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Draft } from "@/lib/api";
import { useSaved } from "@/lib/saved";

type Text = { subject: string; body: string };

/** `original` is the draft before any edits. Drafts stored by older versions lack it. */
type Stored = Text & { original?: Text };

/** The blanks a draft leaves, such as "[your name]". They are listed by their first word
 * because paper titles have brackets too. The same list is in backend/draft/email_draft.py. */
const BLANK = /\[(?:your|year|major|relevant|skills|Add)\b[^\]]*\]/g;

const same = (a: Text, b: Text) => a.subject === b.subject && a.body === b.body;

/** The student's saved version. Storage can be off, for example in private windows. */
function readSaved(key: string): Stored | null {
  try {
    const saved = JSON.parse(localStorage.getItem(key) ?? "null");
    return typeof saved?.subject === "string" && typeof saved?.body === "string"
      ? saved
      : null;
  } catch {
    return null;
  }
}

function save(key: string, text: Stored | null) {
  try {
    if (text) localStorage.setItem(key, JSON.stringify(text));
    else localStorage.removeItem(key);
  } catch {
    // The draft still works. It just won't be there after a reload.
  }
}

const noChanges = () => () => {};

type Props = { professorId: string; storageKey: string; draft: Draft };

export function DraftEditor(props: Props) {
  // The server can't see saved edits, so the editor starts over in the browser.
  const inBrowser = useSyncExternalStore(
    noChanges,
    () => true,
    () => false,
  );
  return <Editor key={String(inBrowser)} {...props} inBrowser={inBrowser} />;
}

function Editor({
  professorId,
  storageKey,
  draft,
  inBrowser,
}: Props & { inBrowser: boolean }) {
  // The server picks new random formats each time it is asked, even while this
  // professor stays open. So the ones from the first time are kept.
  const [formats] = useState<Text[]>(() => [
    { subject: draft.subject, body: draft.body },
    ...draft.others,
  ]);
  const [{ text, original }, setDraft] = useState(() => {
    const stored = inBrowser ? readSaved(storageKey) : null;
    return stored
      ? {
          text: { subject: stored.subject, body: stored.body },
          original: stored.original ?? formats[0],
        }
      : { text: formats[0], original: formats[0] };
  });
  const [status, setStatus] = useState("");
  const bodyRef = useRef<HTMLTextAreaElement>(null);

  const edited = !same(text, original);

  // A saved professor keeps the same email, even if the student hasn't edited it.
  const starred = useSaved().some((s) => s.id === professorId);
  useEffect(() => {
    // Before `inBrowser`, the stored draft hasn't been read and must not be replaced.
    if (!inBrowser) return;
    if (starred || edited) save(storageKey, { ...text, original });
    else save(storageKey, null);
  }, [inBrowser, starred, edited, storageKey, text, original]);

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

  function tryAnother() {
    const next =
      formats[(formats.findIndex((f) => same(f, original)) + 1) % formats.length];
    setDraft({ text: next, original: next });
    setStatus("New format");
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
    } catch {
      setStatus("Your browser blocked copying. Select the text and copy it.");
    }
  }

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
        {edited ? (
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button type="button" variant="outline">
                <ShuffleIcon />
                Try another format
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Replace your edits?</AlertDialogTitle>
                <AlertDialogDescription>
                  A new format replaces the whole email. You can’t get your edits
                  back afterwards.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Keep my edits</AlertDialogCancel>
                <AlertDialogAction onClick={tryAnother}>
                  Try another format
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        ) : (
          <Button type="button" variant="outline" onClick={tryAnother}>
            <ShuffleIcon />
            Try another format
          </Button>
        )}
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
        <span role="status" className="px-2 text-muted-foreground">
          {status}
        </span>
      </div>
    </section>
  );
}
