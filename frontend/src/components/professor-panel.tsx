import type { ProfessorDetail } from "@/lib/api";
import { DraftEditor } from "./draft-editor";
import { PaperLine } from "./paper-line";
import { StarButton } from "./star-button";

const TOGGLE = "cursor-pointer py-3 font-semibold text-action";

/** The open professor: the draft first, and the background folded away below. */
export function ProfessorPanel({
  professor,
  interest,
}: {
  professor: ProfessorDetail;
  interest: string;
}) {
  const { id, name, department, draft, papers, summary } = professor;
  const about = draft.paper;

  return (
    <article>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <h1 className="font-display text-3xl font-bold tracking-tight">
          {name}
        </h1>
        <StarButton withLabel professor={{ id, name, department, q: interest }} />
      </div>
      <p className="mt-2 text-muted">
        {[
          professor.title,
          professor.title.includes(department) ? "" : department,
          professor.school,
        ]
          .filter(Boolean)
          .join(", ")}
        {professor.profile_url && (
          <>
            {". "}
            <a
              href={professor.profile_url}
              target="_blank"
              rel="noreferrer"
              className="text-action underline underline-offset-4"
            >
              UCI profile
            </a>
          </>
        )}
      </p>

      {about && (
        <section className="mt-8">
          <h2 className="text-sm font-semibold">The paper in this draft</h2>
          <p className="mt-1 text-lg leading-snug">
            <PaperLine paper={about} />
          </p>
        </section>
      )}

      <div className="mt-8">
        <DraftEditor
          key={`${id}|${interest}`}
          storageKey={`draft|${id}|${interest}`}
          draft={draft}
        />
      </div>

      <div className="mt-10 divide-y divide-line border-y border-line">
        {about?.abstract && (
          <details>
            <summary className={TOGGLE}>The paper’s abstract</summary>
            <p className="max-w-prose pb-5 leading-relaxed">{about.abstract}</p>
          </details>
        )}
        {papers.length > 1 && (
          <details>
            <summary className={TOGGLE}>
              All {papers.length} matching papers
            </summary>
            <ul className="space-y-3 pb-5 leading-snug">
              {papers.map((paper, i) => (
                <li key={i}>
                  <PaperLine paper={paper} />
                </li>
              ))}
            </ul>
          </details>
        )}
        {summary && (
          <details>
            <summary className={TOGGLE}>A recent project, summarized</summary>
            <p className="max-w-prose leading-relaxed">{summary}</p>
            <p className="max-w-prose pt-2 pb-5 text-sm text-muted">
              Written by AI from the abstract of “{professor.summary_paper}”.
            </p>
          </details>
        )}
      </div>
    </article>
  );
}
