"use client";

import { CopyIcon, InfoIcon } from "lucide-react";
import { useRef, useState, useSyncExternalStore } from "react";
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

type Text = { subject: string; body: string };

/** The student's saved version. Storage can be off, for example in private windows. */
function readSaved(key: string): Text | null {
  try {
    const saved = JSON.parse(localStorage.getItem(key) ?? "null");
    return typeof saved?.subject === "string" && typeof saved?.body === "string"
      ? saved
      : null;
  } catch {
    return null;
  }
}

function save(key: string, text: Text | null) {
  try {
    if (text) localStorage.setItem(key, JSON.stringify(text));
    else localStorage.removeItem(key);
  } catch {
    // The draft still works. It just won't be there after a reload.
  }
}

const noChanges = () => () => {};

export function DraftEditor(props: { storageKey: string; draft: Draft }) {
  // The server can't see saved edits, so the editor starts over in the browser.
  const inBrowser = useSyncExternalStore(
    noChanges,
    () => true,
    () => false,
  );
  return <Editor key={String(inBrowser)} {...props} inBrowser={inBrowser} />;
}

function Editor({
  storageKey,
  draft,
  inBrowser,
}: {
  storageKey: string;
  draft: Draft;
  inBrowser: boolean;
}) {
  const original = { subject: draft.subject, body: draft.body };
  const [text, setText] = useState<Text>(
    () => (inBrowser && readSaved(storageKey)) || original,
  );
  const [status, setStatus] = useState("");
  const bodyRef = useRef<HTMLTextAreaElement>(null);

  const edited = text.subject !== draft.subject || text.body !== draft.body;
  // Where each blank left in the email starts and ends. "[your name]" is there twice.
  const blanks = draft.blanks
    .flatMap((blank) => {
      const found: [number, number][] = [];
      let at = text.body.indexOf(blank);
      while (at >= 0) {
        found.push([at, at + blank.length]);
        at = text.body.indexOf(blank, at + 1);
      }
      return found;
    })
    .sort((a, b) => a[0] - b[0]);

  function change(next: Text) {
    setText(next);
    setStatus("");
    save(storageKey, next);
  }

  function undo() {
    setText(original);
    setStatus("");
    save(storageKey, null);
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
