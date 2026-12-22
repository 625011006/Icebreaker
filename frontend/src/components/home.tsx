"use client";

import { useEffect } from "react";
import { Button } from "@/components/ui/button";
import type { ProfessorDetail } from "@/lib/api";
import { ask, useAnswer } from "@/lib/ask";
import { type View, link, readLink } from "@/lib/links";
import type { Student } from "@/lib/supabase/server";
import { useHash } from "@/lib/view";
import { AccountMenu } from "./account-menu";
import { AccountSync } from "./account-sync";
import { Notice } from "./notice";
import { ProfessorList, useSearch } from "./professor-list";
import { ProfessorPanel } from "./professor-panel";
import { SearchForm } from "./search-form";
import { SignIn } from "./sign-in";

export function SearchIsDown({ retry }: { retry: () => void }) {
  return (
    <Notice title="Search isn’t working right now">
      <p>
        This is a problem on our side, not yours. Try again in a few minutes. Anything
        you saved is safe.
      </p>
      <Button size="sm" className="mt-3" onClick={retry}>
        Try again
      </Button>
    </Notice>
  );
}

/** The whole site for a student who is signed in, or for anyone without accounts. */
export function Home({ student }: { student: Student | "off" }) {
  const hash = useHash();
  // Only the browser knows what to show, so the server sends an empty page.
  if (hash === null) return null;
  return <Page student={student} view={readLink(hash)} />;
}

function Page({ student, view }: { student: Student | "off"; view: View }) {
  const { q, school, department, p } = view;
  const search = useSearch(view);
  const question = p ? { id: p, interest: q } : null;
  const opened = useAnswer<typeof question, ProfessorDetail>("professor", question);
  const professor = opened?.status === "ready" ? opened.data : null;
  const found = search.found;

  useEffect(() => {
    document.title = professor ? `Email to ${professor.name} | IceBreaker` : "IceBreaker";
  }, [professor]);

  if (search.status === "signed out" || opened?.status === "signed out")
    return <SignIn failed={false} />;

  return (
    <div className="mx-auto max-w-6xl lg:grid lg:grid-cols-[1fr_21rem]">
      <main className="min-w-0 px-5 pb-12 sm:px-8 lg:pr-14 lg:pb-20">
        <header className="flex items-center justify-between py-6">
          <a href="#" className="font-display text-xl font-bold">
            IceBreaker
          </a>
          {student !== "off" && <AccountMenu email={student.email} />}
        </header>
        {student !== "off" && (
          <AccountSync studentId={student.id} q={q} p={professor ? p : ""} />
        )}
        <div className={p ? "" : "pt-6 lg:pt-24"}>
          <SearchForm view={view} />
        </div>
        <div className="mt-10 space-y-8">
          {found?.with_papers === 0 && (
            <Notice title="Papers aren’t available yet">
              For now, a search can only match names and departments.
            </Notice>
          )}
          {p && (
            <a
              href={link({ ...view, p: "" })}
              className="block font-semibold text-primary hover:underline lg:hidden"
            >
              Back to the list
            </a>
          )}
          {opened?.status === "failed" || (!p && search.status === "failed") ? (
            <SearchIsDown
              retry={() => {
                if (search.status === "failed") search.retry();
                if (question) void ask("professor", question);
              }}
            />
          ) : professor ? (
            <ProfessorPanel key={`${p}|${q}`} professor={professor} interest={q} />
          ) : opened?.status === "loading" ? (
            <p role="status" className="text-lg text-muted-foreground">
              Writing a draft…
            </p>
          ) : p ? (
            <Notice title="This professor isn’t in the list anymore">
              Search for a topic or pick someone else.
            </Notice>
          ) : q && search.status === "ready" && found?.matching === 0 ? (
            <Notice title="No professor’s papers use those words">
              Try other words for the same topic, or the name of a method or
              object. “Glaciers” finds more than “cold places”.
            </Notice>
          ) : (
            <p className="hidden max-w-md text-lg text-muted-foreground lg:block">
              {q
                ? "Pick a professor on the right to see the matching papers and a draft email."
                : "Say what you’re curious about, or pick a professor on the right."}
            </p>
          )}
        </div>
      </main>
      {/* On a phone the open professor takes the whole screen. */}
      <aside
        key={view.saved ? "saved" : `${q}|${school}|${department}`}
        aria-label="Professors"
        className={`lg:sticky lg:top-0 lg:block lg:h-dvh lg:overflow-y-auto lg:border-x ${
          p ? "hidden" : ""
        }`}
      >
        <ProfessorList view={view} search={search} />
      </aside>
    </div>
  );
}
