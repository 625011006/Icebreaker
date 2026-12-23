"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  addToAccount,
  countUse,
  hasUnsentDrafts,
  openAccount,
  sendDrafts,
  useAccount,
} from "@/lib/account";
import { allBrowserDrafts, store } from "@/lib/browser-storage";
import { setBrowserOutreach, useBrowserOutreach } from "@/lib/outreach";
import { setBrowserSaved, useBrowserSaved } from "@/lib/saved";
import { setBrowserFormats, useBrowserFormats } from "@/lib/starred-formats";

const counted = new Set<string>(); // so going back to a page doesn't count twice
const DECLINED = "keep-in-browser"; // the student who said no to moving things over

const never = () => () => {};
const readDeclined = () => {
  try {
    return localStorage.getItem(DECLINED) ?? "";
  } catch {
    return "";
  }
};

/** Offers to move what was saved before there were accounts. */
function MoveOffer({ studentId }: { studentId: string }) {
  const account = useAccount();
  const saved = useBrowserSaved();
  const formats = useBrowserFormats();
  const outreach = useBrowserOutreach();
  const declined = useSyncExternalStore(never, readDeclined, () => "");
  const [hidden, setHidden] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  if (hidden || account.status !== "ready" || declined === JSON.stringify(studentId))
    return null;
  // A draft the account already has stays in the browser, so neither is lost.
  const drafts = allBrowserDrafts().filter(([key]) => !account.drafts.has(key));
  if (saved.length + drafts.length + formats.length + outreach.length === 0) return null;

  const what = [
    saved.length > 0 &&
      `${saved.length} saved ${saved.length === 1 ? "professor" : "professors"}`,
    drafts.length > 0 && `${drafts.length} ${drafts.length === 1 ? "draft" : "drafts"}`,
    formats.length > 0 &&
      `${formats.length} starred ${formats.length === 1 ? "format" : "formats"}`,
    outreach.length > 0 &&
      `${outreach.length} sent ${outreach.length === 1 ? "email" : "emails"} you marked`,
  ].filter((part) => part !== false);

  async function move() {
    setBusy(true);
    setFailed(false);
    if (await addToAccount(saved, drafts, formats, outreach)) {
      setBrowserSaved([]);
      setBrowserFormats([]);
      setBrowserOutreach([]);
      drafts.forEach(([key]) => store(key, null));
    } else setFailed(true);
    setBusy(false);
  }

  return (
    <Alert role="note" className="p-5">
      <AlertTitle>Move your saved work to your account?</AlertTitle>
      <AlertDescription>
        This browser has {new Intl.ListFormat("en").format(what)} from before you
        signed in. If someone else saved them, leave them here.
        {failed && (
          <span role="alert" className="block text-destructive">
            That didn’t work. Check your connection and try again.
          </span>
        )}
      </AlertDescription>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button size="sm" disabled={busy} onClick={move}>
          Move to my account
        </Button>
        <Button
          size="sm"
          variant="ghost"
          disabled={busy}
          onClick={() => {
            store(DECLINED, studentId);
            setHidden(true);
          }}
        >
          Leave them here
        </Button>
      </div>
    </Alert>
  );
}

/** Loads the account, counts use, and says so when something isn't saved. */
export function AccountSync({
  studentId,
  q,
  p,
}: {
  studentId: string;
  q: string;
  p: string;
}) {
  const { status, problem } = useAccount();

  useEffect(() => void openAccount(studentId), [studentId]);

  useEffect(() => {
    const count = (kind: "search" | "draft", what: string) => {
      const key = `${kind}|${what}`;
      if (!what || counted.has(key)) return;
      counted.add(key);
      countUse(kind);
    };
    count("search", q);
    count("draft", p && `${p}|${q}`);
  }, [q, p]);

  useEffect(() => {
    const onHide = () => {
      if (document.visibilityState === "hidden") void sendDrafts();
    };
    // Asks before closing the page while an edit is still on its way.
    const onClose = (event: BeforeUnloadEvent) => {
      if (!hasUnsentDrafts()) return;
      void sendDrafts();
      event.preventDefault();
    };
    document.addEventListener("visibilitychange", onHide);
    window.addEventListener("beforeunload", onClose);
    return () => {
      document.removeEventListener("visibilitychange", onHide);
      window.removeEventListener("beforeunload", onClose);
    };
  }, []);

  if (status === "failed")
    return (
      <Alert className="mb-8 p-5">
        <AlertTitle>Your saved work didn’t load</AlertTitle>
        <AlertDescription>
          You can still search and copy drafts, but not save or edit them yet.
        </AlertDescription>
        <Button
          size="sm"
          className="mt-3 justify-self-start"
          onClick={() => openAccount(studentId, true)}
        >
          Try again
        </Button>
      </Alert>
    );
  return (
    <div className="mb-8 space-y-4 empty:hidden">
      {problem && (
        <Alert className="p-5">
          <AlertDescription className="text-foreground">{problem}</AlertDescription>
          {hasUnsentDrafts() && (
            <Button
              size="sm"
              className="mt-3 justify-self-start"
              onClick={() => sendDrafts()}
            >
              Try again
            </Button>
          )}
        </Alert>
      )}
      <MoveOffer studentId={studentId} />
    </div>
  );
}
