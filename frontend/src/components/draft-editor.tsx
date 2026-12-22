"use client";

import { useRef, useState, useSyncExternalStore } from "react";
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

const FIELD =
  "mt-1 block w-full rounded-md border border-line bg-page px-3 py-2 text-base text-ink";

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
    <button
      type="button"
      onClick={() => copy(what, value)}
      className="text-sm font-semibold text-action hover:underline"
    >
      Copy<span className="sr-only"> {what.toLowerCase()}</span>
    </button>
  );

  return (
    <section aria-labelledby="draft-heading" className="min-w-0">
      <h2 id="draft-heading" className="font-display text-2xl font-bold">
        Your draft
      </h2>
      <p className="mt-1 text-muted">
        Change anything you like. IceBreaker never sends it. When it sounds like
        you, copy it into your own email.
      </p>

      {draft.warning && (
        <p className="mt-4 rounded-md border border-line bg-panel px-4 py-3">
          {draft.warning}
        </p>
      )}

      <div className="mt-6 space-y-5">
        <div>
          <div className="flex justify-between">
            <span className="text-sm font-semibold">To</span>
            {draft.to && copyButton("Address", draft.to)}
          </div>
          <p className="mt-1 break-words">
            {draft.to || "We have no email address for this professor."}
          </p>
        </div>
        <div>
          <div className="flex justify-between">
            <label htmlFor="subject" className="text-sm font-semibold">
              Subject
            </label>
            {copyButton("Subject", text.subject)}
          </div>
          <input
            id="subject"
            value={text.subject}
            onChange={(e) => change({ ...text, subject: e.target.value })}
            className={FIELD}
          />
        </div>
        <div>
          <label htmlFor="body" className="text-sm font-semibold">
            Email
          </label>
          <textarea
            id="body"
            ref={bodyRef}
            rows={18}
            value={text.body}
            onChange={(e) => change({ ...text, body: e.target.value })}
            className={`${FIELD} field-sizing-content min-h-80 leading-relaxed`}
          />
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-3">
        <button
          type="button"
          onClick={() => copy("Email", text.body)}
          className="h-11 rounded-md bg-action px-5 font-semibold text-on-action"
        >
          Copy email
        </button>
        {blanks.length > 0 && (
          <button
            type="button"
            onClick={goToBlank}
            className="font-semibold text-action hover:underline"
          >
            Go to next blank ({blanks.length} left)
          </button>
        )}
        {edited && (
          <button
            type="button"
            onClick={() => {
              if (!window.confirm("Replace your edits with the original draft?"))
                return;
              setText(original);
              setStatus("");
              save(storageKey, null);
            }}
            className="text-muted hover:underline"
          >
            Undo all my edits
          </button>
        )}
        <span role="status" className="text-muted">
          {status}
        </span>
      </div>
    </section>
  );
}
