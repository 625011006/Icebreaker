"use client";

import { FileTextIcon } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { loadResume, removeResume, saveResume, useAccount } from "@/lib/account";
import { resumeProblem } from "@/lib/student-profile";

const DAY = new Intl.DateTimeFormat("en-US", { dateStyle: "medium" });
const FAILED = "That didn’t work. Check your connection and try again.";

/** One PDF, kept in the account for the student alone. */
export function ResumeField() {
  const { resume } = useAccount();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");

  /** Shows what is going on, and says so when it fails. */
  async function run(doing: string, action: () => Promise<string>) {
    setBusy(doing);
    setProblem("");
    setProblem(await action().catch(() => FAILED));
    setBusy("");
  }

  const upload = (file: File) =>
    run("Uploading…", async () => {
      // Only the start is read before the size is known to be fine.
      const start = new Uint8Array(await file.slice(0, 5).arrayBuffer());
      const wrong = resumeProblem(start, file.size);
      if (wrong) return wrong;
      const content = new Uint8Array(await file.arrayBuffer());
      return (await saveResume(file.name.slice(-200), content)) ? "" : FAILED;
    });

  const download = () =>
    run("Downloading…", async () => {
      const file = await loadResume();
      if (!file) return FAILED;
      const address = URL.createObjectURL(file);
      const anchor = document.createElement("a");
      anchor.href = address;
      anchor.download = resume?.name ?? "resume.pdf";
      anchor.click();
      // Some browsers start reading only after this function has ended.
      setTimeout(() => URL.revokeObjectURL(address), 60_000);
      return "";
    });

  return (
    <section aria-labelledby="resume" className="space-y-4">
      <div>
        <h2 id="resume" className="font-semibold">
          Resume
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Keep it here so it’s ready to attach when a professor asks. Professors and other
          students can’t see it, and IceBreaker never sends it.
        </p>
      </div>
      {resume && (
        <div className="flex items-center gap-3 rounded-lg border p-4">
          <FileTextIcon className="size-5 shrink-0 text-muted-foreground" />
          <div className="min-w-0">
            <p className="font-medium break-words">{resume.name}</p>
            <p className="text-sm text-muted-foreground">
              Added {DAY.format(new Date(resume.uploaded_at))}
            </p>
          </div>
        </div>
      )}
      <input
        ref={input}
        type="file"
        accept="application/pdf,.pdf"
        aria-label="Resume file"
        className="hidden"
        onChange={({ target }) => {
          const file = target.files?.[0];
          target.value = ""; // so that picking the same file again counts
          if (file) void upload(file);
        }}
      />
      <div className="flex flex-wrap items-center gap-2">
        {resume && (
          <Button type="button" disabled={busy !== ""} onClick={download}>
            Download
          </Button>
        )}
        <Button
          type="button"
          variant={resume ? "outline" : "default"}
          disabled={busy !== ""}
          onClick={() => input.current?.click()}
        >
          {resume ? "Replace" : "Upload a PDF"}
        </Button>
        {resume && (
          <Button
            type="button"
            variant="ghost"
            className="text-destructive"
            disabled={busy !== ""}
            onClick={() =>
              run("Removing…", async () => ((await removeResume()) ? "" : FAILED))
            }
          >
            Remove
          </Button>
        )}
        <span role="status" className="text-muted-foreground">
          {busy}
        </span>
      </div>
      {!resume && <p className="text-sm text-muted-foreground">PDF only, up to 2 MB.</p>}
      {problem && (
        <p role="alert" className="text-destructive">
          {problem}
        </p>
      )}
    </section>
  );
}
