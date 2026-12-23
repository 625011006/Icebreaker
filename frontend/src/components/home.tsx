"use client";

import { StarIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import type { ProfessorDetail } from "@/lib/api";
import { ask, forgetProfessors, useAnswer } from "@/lib/ask";
import type { Listing } from "@/lib/claim";
import { type View, link, readLink } from "@/lib/links";
import type { Student } from "@/lib/supabase/server";
import { useHash } from "@/lib/view";
import { AccountMenu } from "./account-menu";
import { AccountSync } from "./account-sync";
import type { Picked } from "./draft-editor";
import { Example, FormatsList } from "./formats-list";
import { Notice } from "./notice";
import { FollowUpReminder } from "./outreach-tracker";
import { ProfessorList, useSearch } from "./professor-list";
import { ProfessorPanel } from "./professor-panel";
import { MINE, ProfilePage } from "./profile-page";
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
  const { q, school, department, p, only, formats, profile } = view;
  const format = formats ? view.format : "";
  const [picked, setPicked] = useState<Picked | null>(null);
  const search = useSearch(view);
  const question = p ? { id: p, interest: q } : null;
  const opened = useAnswer<typeof question, ProfessorDetail>("professor", question);
  const professor = opened?.status === "ready" ? opened.data : null;
  const found = search.found;
  const mine = useAnswer<typeof MINE, Listing>("listing", student === "off" ? null : MINE);
  const own = mine?.status === "ready" ? mine.data : undefined;
  // A phone has room for one: the formats, or what is open beside them.
  const listOnPhone = profile ? false : formats ? p || !format : !p;

  useEffect(() => {
    document.title = professor
      ? `Email to ${professor.name} | IceBreaker`
      : formats
        ? "Email formats | IceBreaker"
        : profile
          ? "Your profile | IceBreaker"
          : "IceBreaker";
  }, [professor, formats, profile]);

  function pick(name: string) {
    if (p) setPicked({ name });
    // On a phone the draft or the example takes the place of the list.
    const phone = !window.matchMedia("(min-width: 64rem)").matches;
    if (!p) window.location.hash = link({ ...view, format: name });
    else if (phone) window.location.hash = link({ ...view, formats: false });
    if (phone) requestAnimationFrame(() => window.scrollTo(0, 0));
  }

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
            {own?.person && (
              <Button asChild variant="ghost" size="sm" className="text-muted-foreground">
                <a href={link({ profile: true })} aria-current={profile ? "page" : undefined}>
                  Your profile
                </a>
              </Button>
            )}
            <Button
              asChild
              variant="ghost"
              size="sm"
              className={`text-muted-foreground ${own?.person ? "max-sm:hidden" : ""}`}
            >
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
        {own?.person && !own.claim && !profile && (
          <div className="mb-8">
            <Notice title={`${own.person.name}, students can find you here`}>
              Say whether you’re taking undergraduates and how to contact you, or hide
              your profile.{" "}
              <a
                href={link({ profile: true })}
                className="text-primary underline underline-offset-4"
              >
                Set up your profile
              </a>
            </Notice>
          </div>
        )}
        {!profile && (
          <div className={p || formats ? "" : "pt-6 lg:pt-24"}>
            <SearchForm view={view} />
          </div>
        )}
        <div className={`${profile ? "mt-4" : "mt-10"} space-y-8 ${formats && listOnPhone ? "max-lg:hidden" : ""}`}>
          {!p && !formats && !profile && <FollowUpReminder />}
          {found?.with_papers === 0 && (
            <Notice title="Papers aren’t available yet">
              For now, a search can only match names and departments.
            </Notice>
          )}
          {(p || format) && (
            <a
              href={link(p ? { ...view, p: "" } : { ...view, format: "" })}
              className="block font-semibold text-primary hover:underline lg:hidden"
            >
              Back to the list
            </a>
          )}
          {profile ? (
            <ProfilePage
              answer={mine}
              signedInAs={student === "off" ? "" : student.email}
              onSaved={() => {
                forgetProfessors();
                search.retry();
                void ask("listing", MINE);
              }}
            />
          ) : formats && !p ? (
            <Example name={format} />
          ) : opened?.status === "failed" || (!p && search.status === "failed") ? (
            <SearchIsDown
              retry={() => {
                if (search.status === "failed") search.retry();
                if (question) void ask("professor", question);
              }}
            />
          ) : professor ? (
            <ProfessorPanel
              key={`${p}|${q}`}
              professor={professor}
              view={view}
              picked={picked}
            />
          ) : opened?.status === "loading" ? (
            <p role="status" className="text-lg text-muted-foreground">
              Writing a draft…
            </p>
          ) : p ? (
            <Notice title="This professor isn’t in the list anymore">
              Search for a topic or pick someone else.
            </Notice>
          ) : q && search.status === "ready" && !only && found?.matching === 0 ? (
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
      {/* On a phone the open professor or example takes the whole screen. */}
      <aside
        key={formats ? "formats" : view.list || `${q}|${school}|${department}|${only}`}
        aria-label={formats ? "Email formats" : "Professors"}
        className={`lg:sticky lg:top-0 lg:block lg:h-dvh lg:overflow-y-auto lg:border-x ${
          listOnPhone ? "" : "hidden"
        }`}
      >
        {formats ? (
          <FormatsList view={view} onPick={pick} />
        ) : (
          <ProfessorList view={view} search={search} />
        )}
      </aside>
    </div>
  );
}
