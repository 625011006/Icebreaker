"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { saveProfile, skipWelcome } from "@/lib/account";
import { link } from "@/lib/links";
import { NEW_PROFILE } from "@/lib/student-profile";
import { StudentFields } from "./student-fields";

/** The first thing a new student sees. They can skip it, and it never comes back. */
export function Welcome({ name }: { name: string }) {
  const [fields, setFields] = useState(() => ({ ...NEW_PROFILE, name: name.slice(0, 100) }));
  const [state, setState] = useState<"" | "saving" | "failed">("");

  async function save() {
    setState("saving");
    const profile = { ...fields, interests: fields.interests.trim() };
    if (!(await saveProfile(profile))) return setState("failed");
    window.location.hash = link({ matches: true });
  }

  return (
    <section aria-labelledby="welcome" className="mx-auto max-w-md pt-6 lg:pt-16">
      <h1 id="welcome" className="font-display text-3xl font-bold tracking-tight">
        {name ? `Welcome, ${name.split(/\s+/)[0]}` : "Welcome to IceBreaker"}
      </h1>
      <p className="mt-3 text-lg text-muted-foreground">
        Tell us your major and year, and we’ll show you five UCI professors to start with.
      </p>
      <form
        className="mt-8 space-y-6"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <StudentFields
          fields={fields}
          onChange={(part) => {
            setFields({ ...fields, ...part });
            setState("");
          }}
        />
        <div className="flex flex-wrap items-center gap-2">
          <Button size="lg" disabled={!fields.major || !fields.year || state === "saving"}>
            {state === "saving" ? "Finding professors…" : "Show my professors"}
          </Button>
          <Button
            type="button"
            size="lg"
            variant="ghost"
            className="text-muted-foreground"
            onClick={() => skipWelcome({ ...NEW_PROFILE, name: fields.name })}
          >
            Skip for now
          </Button>
        </div>
        {state === "failed" && (
          <p role="alert" className="text-destructive">
            That wasn’t saved. Check your connection and try again, or skip this step.
          </p>
        )}
        <p className="text-sm text-muted-foreground">
          Professors and other students can’t see this. You can change it at any time under
          Profile.
        </p>
      </form>
    </section>
  );
}
