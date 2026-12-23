"use client";

import { StarIcon } from "lucide-react";
import { useEffect } from "react";
import { Button } from "@/components/ui/button";
import type { ProfessorDetail } from "@/lib/api";
import { ask, useAnswer } from "@/lib/ask";
import { type View, link, readLink } from "@/lib/links";
import type { Student } from "@/lib/supabase/server";
import { useHash } from "@/lib/view";
import { AccountMenu } from "./account-menu";
import { AccountSync } from "./account-sync";
import { FormatsPage } from "./formats-page";
import { Notice } from "./notice";
import { ProfessorList, useSearch } from "./professor-list";
import { ProfessorPanel } from "./professor-panel";
import { SearchForm } from "./search-form";
import { SearchIsDown } from "./search-is-down";
import { SignIn } from "./sign-in";

/** The whole site for a student who is signed in, or for anyone without accounts. */
export function Home({ student }: { student: Student | "off" }) {
  const hash = useHash();
  // Only the browser knows what to show, so the server sends an empty page.
  if (hash === null) return null;
  return <Page student={student} view={readLink(hash)} />;
}

function Page({ student, view }: { student: Student | "off"; view: View }) {
  const { q, school, department, p, formats } = view;
  const search = useSearch(view);
  const question = p ? { id: p, interest: q } : null;
  const opened = useAnswer<typeof question, ProfessorDetail>("professor", question);
  const professor = opened?.status === "ready" ? opened.data : null;
  const found = search.found;

  useEffect(() => {
    document.title = formats
      ? "Email formats | IceBreaker"
      : professor
        ? `Email to ${professor.name} | IceBreaker`
        : "IceBreaker";
  }, [professor, formats]);

  if (search.status === "signed out" || opened?.status === "signed out")
    return <SignIn failed={false} />;

  return (
    <div className="mx-auto max-w-6xl lg:grid lg:grid-cols-[1fr_21rem]">
      <main className="min-w-0 px-5 pb-12 sm:px-8 lg:pr-14 lg:pb-20">
        <header className="flex items-center justify-between py-6">
          <a href="#" className="font-display text-xl font-bold">
            IceBreaker
          </a>
          <div className="flex items-center gap-1">
            <Button asChild variant="ghost" size="sm" className="text-muted-foreground">
              <a
                href={link({ ...view, formats: true })}
                aria-current={formats ? "page" : undefined}
              >
                <StarIcon className="max-sm:hidden" />
                Email formats
              </a>
            </Button>
            {student !== "off" && <AccountMenu email={student.email} />}
          </div>
        </header>
        {student !== "off" && (
          <AccountSync studentId={student.id} q={q} p={professor ? p : ""} />
        )}
        <div className={p || formats ? "" : "pt-6 lg:pt-24"}>
          <SearchForm view={view} />
        </div>
        <div className="mt-10 space-y-8">
          {found?.with_papers === 0 && (
            <Notice title="Papers aren’t available yet">
              For now, a search can only match names and departments.
            </Notice>
          )}
          {(p || formats) && (
            <a
              href={link(formats ? { ...view, formats: false } : { ...view, p: "" })}
              className={`block font-semibold text-primary hover:underline ${
                formats && p ? "" : "lg:hidden"
              }`}
            >
              {formats && p ? "Back to the draft" : "Back to the list"}
            </a>
          )}
          {formats ? (
            <FormatsPage />
          ) : opened?.status === "failed" || (!p && search.status === "failed") ? (
            <SearchIsDown
              retry={() => {
                if (search.status === "failed") search.retry();
                if (question) void ask("professor", question);
              }}
            />
          ) : professor ? (
            <ProfessorPanel key={`${p}|${q}`} professor={professor} view={view} />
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
      {/* On a phone the open professor or the formats take the whole screen. */}
      <aside
        key={view.saved ? "saved" : `${q}|${school}|${department}`}
        aria-label="Professors"
        className={`lg:sticky lg:top-0 lg:block lg:h-dvh lg:overflow-y-auto lg:border-x ${
          p || formats ? "hidden" : ""
        }`}
      >
        <ProfessorList view={view} search={search} />
      </aside>
    </div>
  );
}
