import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import type { ProfessorDetail } from "@/lib/api";
import { draftKey } from "@/lib/browser-storage";
import { type View, link } from "@/lib/links";
import { hasAccounts } from "@/lib/supabase/keys";
import { DraftEditor, type Picked } from "./draft-editor";
import { BusyNote, OutreachTracker } from "./outreach-tracker";
import { PaperLine } from "./paper-line";
import { ProfileNote } from "./profile-note";
import { StarButton } from "./star-button";

/** The open professor: the draft first, and the background folded away below. */
export function ProfessorPanel({
  professor,
  view,
  picked,
}: {
  professor: ProfessorDetail;
  view: View;
  picked: Picked | null;
}) {
  const { id, name, department, draft, papers, summary, profile } = professor;
  const title = profile?.title || professor.title;
  const interest = view.q;
  const about = draft.paper;
  const toKeep = { id, name, department, q: interest };

  return (
    <article>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <h1 className="font-display text-3xl font-bold tracking-tight">
          {name}
        </h1>
        <StarButton withLabel professor={toKeep} />
      </div>
      <p className="mt-2 text-muted-foreground">
        {[
          title,
          title.includes(department) ? "" : department,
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
              className="text-primary underline underline-offset-4"
            >
              UCI profile
            </a>
          </>
        )}
        {hasAccounts && !profile && (
          <>
            {". "}
            <a
              href={link({ profile: true })}
              className="text-primary underline underline-offset-4"
            >
              Is this you?
            </a>
          </>
        )}
      </p>

      {profile && <ProfileNote name={name} profile={profile} />}
      <BusyNote professorId={id} />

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
          professorId={id}
          storageKey={draftKey(id, interest)}
          draft={draft}
          formatsLink={link({ ...view, formats: true })}
          picked={picked}
        />
        <OutreachTracker professor={toKeep} />
      </div>

      <Accordion type="multiple" className="mt-10 border-y">
        {about?.abstract && (
          <AccordionItem value="abstract">
            <AccordionTrigger>The paper’s abstract</AccordionTrigger>
            <AccordionContent className="max-w-prose leading-relaxed">
              {about.abstract}
            </AccordionContent>
          </AccordionItem>
        )}
        {papers.length > 1 && (
          <AccordionItem value="papers">
            <AccordionTrigger>
              All {papers.length} matching papers
            </AccordionTrigger>
            <AccordionContent>
              <ul className="space-y-3 leading-snug">
                {papers.map((paper, i) => (
                  <li key={i}>
                    <PaperLine paper={paper} />
                  </li>
                ))}
              </ul>
            </AccordionContent>
          </AccordionItem>
        )}
        {summary && (
          <AccordionItem value="summary">
            <AccordionTrigger>A recent project, summarized</AccordionTrigger>
            <AccordionContent className="max-w-prose space-y-2 leading-relaxed">
              <p>{summary}</p>
              <p className="text-sm text-muted-foreground">
                Written by AI from the abstract of “{professor.summary_paper}”.
              </p>
            </AccordionContent>
          </AccordionItem>
        )}
      </Accordion>
    </article>
  );
}
