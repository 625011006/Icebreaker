import type { Metadata } from "next";
import Link from "next/link";
import { AccountMenu } from "@/components/account-menu";
import { AccountSync } from "@/components/account-sync";
import { Notice, Offline } from "@/components/notice";
import { ProfessorList, type Row } from "@/components/professor-list";
import { ProfessorPanel } from "@/components/professor-panel";
import { SearchForm } from "@/components/search-form";
import { SignIn } from "@/components/sign-in";
import { type Person, getProfessor, one, searchProfessors } from "@/lib/api";
import { type View, link } from "@/lib/links";
import { getStudent } from "@/lib/supabase/server";

async function readView({ searchParams }: PageProps<"/">): Promise<View> {
  const params = await searchParams;
  return {
    q: one(params.q),
    school: one(params.school),
    department: one(params.department),
    p: one(params.p),
    saved: one(params.list) === "saved",
  };
}

export async function generateMetadata(props: PageProps<"/">): Promise<Metadata> {
  const { p, q } = await readView(props);
  const found = p && (await getStudent()) ? await getProfessor(p, q) : null;
  return found && found !== "offline" ? { title: `Email to ${found.name}` } : {};
}

const row = ({ id, name, department }: Person, note?: string): Row => ({
  id,
  name,
  department,
  note,
});

export default async function Home(props: PageProps<"/">) {
  const view = await readView(props);
  const { q, school, department, p } = view;
  const student = await getStudent();
  if (!student) {
    const { signin } = await props.searchParams;
    return <SignIn next={link(view)} failed={one(signin) === "failed"} />;
  }
  const [found, professor] = await Promise.all([
    searchProfessors({ interest: q, school, department }),
    p ? getProfessor(p, q) : null,
  ]);
  if (!found || found === "offline" || professor === "offline")
    return (
      <main className="mx-auto max-w-2xl px-5 py-16">
        <Offline />
      </main>
    );

  return (
    <div className="mx-auto max-w-6xl lg:grid lg:grid-cols-[1fr_21rem]">
      <main className="min-w-0 px-5 pb-12 sm:px-8 lg:pr-14 lg:pb-20">
        <header className="flex items-center justify-between py-6">
          <Link href="/" className="font-display text-xl font-bold">
            IceBreaker
          </Link>
          {student !== "off" && <AccountMenu email={student.email} />}
        </header>
        {student !== "off" && (
          <AccountSync studentId={student.id} q={q} p={professor ? p : ""} />
        )}
        <div className={p ? "" : "pt-6 lg:pt-24"}>
          <SearchForm view={view} />
        </div>

        <div className="mt-10 space-y-8">
          {found.with_papers === 0 && (
            <Notice title="The papers aren’t on this computer yet">
              Until they are, a search can only match names and departments. The
              project guide explains how to download them, under “How to run
              everything”.
            </Notice>
          )}
          {p && (
            <Link
              href={link({ ...view, p: "" })}
              className="block font-semibold text-primary hover:underline lg:hidden"
            >
              Back to the list
            </Link>
          )}
          {professor ? (
            <ProfessorPanel professor={professor} interest={q} />
          ) : p ? (
            <Notice title="This professor isn’t in the list anymore">
              Search for a topic or pick someone else.
            </Notice>
          ) : q && found.matches.length === 0 ? (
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
        <ProfessorList
          view={view}
          schools={found.schools}
          matches={found.matches.map((m) =>
            row(
              m,
              m.papers.length > 0
                ? `Mentions ${m.matched_terms.join(", ")}`
                : "Only the name or department matches",
            ),
          )}
          others={found.others.map((o) => row(o))}
        />
      </aside>
    </div>
  );
}
