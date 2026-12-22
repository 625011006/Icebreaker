import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { DraftEditor } from "@/components/draft-editor";
import { Offline } from "@/components/notice";
import { PaperLine } from "@/components/paper-line";
import { getProfessor, one } from "@/lib/api";

type Props = PageProps<"/professors/[id]">;

async function load({ params, searchParams }: Props) {
  const interest = one((await searchParams).q);
  const id = decodeURIComponent((await params).id);
  return { interest, found: await getProfessor(id, interest) };
}

export async function generateMetadata(props: Props): Promise<Metadata> {
  const { found } = await load(props);
  return found && found !== "offline"
    ? { title: `Email to ${found.name}` }
    : {};
}

const HEADING = "font-display text-lg font-semibold";

export default async function Professor(props: Props) {
  const { interest, found } = await load(props);
  if (found === "offline") return <Offline />;
  if (!found) notFound();

  const { draft } = found;
  const about = draft.paper;
  const back = interest ? `/?${new URLSearchParams({ q: interest })}` : "/";

  return (
    <main className="pt-2">
      <Link href={back} className="font-semibold text-action hover:underline">
        {interest ? `Back to matches for “${interest}”` : "Back to all professors"}
      </Link>
      <h1 className="mt-6 font-display text-3xl font-bold tracking-tight sm:text-4xl">
        {found.name}
      </h1>
      <p className="mt-2 text-muted">
        {[found.title, found.department, found.school].filter(Boolean).join(", ")}
        {found.profile_url && (
          <>
            {". "}
            <a
              href={found.profile_url}
              target="_blank"
              rel="noreferrer"
              className="text-action underline underline-offset-4"
            >
              UCI profile
            </a>
          </>
        )}
      </p>

      <div className="mt-10 grid gap-12 lg:grid-cols-[1fr_19rem]">
        <DraftEditor
          key={`${found.id}|${interest}`}
          storageKey={`draft|${found.id}|${interest}`}
          draft={draft}
        />
        <aside className="space-y-8 leading-snug">
          {about && (
            <section>
              <h2 className={HEADING}>The paper in this draft</h2>
              <p className="mt-2">
                <PaperLine paper={about} />
              </p>
              {about.abstract && (
                <details className="mt-3">
                  <summary className="cursor-pointer font-semibold text-action">
                    Read the abstract
                  </summary>
                  <p className="mt-2 text-sm leading-relaxed">
                    {about.abstract}
                  </p>
                </details>
              )}
            </section>
          )}
          {found.papers.length > 1 && (
            <section>
              <h2 className={HEADING}>All matching papers</h2>
              <ul className="mt-2 space-y-3 text-sm">
                {found.papers.map((paper, i) => (
                  <li key={i}>
                    <PaperLine paper={paper} />
                  </li>
                ))}
              </ul>
            </section>
          )}
          {found.summary && (
            <section>
              <h2 className={HEADING}>One recent project</h2>
              <p className="mt-2 text-sm leading-relaxed">{found.summary}</p>
              <p className="mt-2 text-sm text-muted">
                Written by AI from the abstract of “{found.summary_paper}”.
              </p>
            </section>
          )}
        </aside>
      </div>
    </main>
  );
}
