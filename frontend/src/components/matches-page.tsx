"use client";

import { Button } from "@/components/ui/button";
import type { Suggested } from "@/lib/api";
import { ask, useAnswer } from "@/lib/ask";
import { link } from "@/lib/links";
import { UNDECLARED } from "@/lib/majors";
import type { StudentProfile } from "@/lib/student-profile";
import { Notice } from "./notice";
import { PaperLine } from "./paper-line";
import { SearchIsDown } from "./search-is-down";
import { StarButton } from "./star-button";

const underlined = "text-primary underline underline-offset-4";

function Card({ person, q }: { person: Suggested; q: string }) {
  const { id, name, department, papers, matched_terms, summary, paper } = person;
  const why = papers.length
    ? `Mentions ${matched_terms.join(", ")}`
    : matched_terms.length
      ? "Matches your topic by name or department"
      : "";
  return (
    <li className="flex items-start gap-2 border-b py-5">
      <div className="min-w-0 flex-1">
        <h2 className="font-display text-xl font-semibold">
          <a href={link({ q: matched_terms.length ? q : "", p: id })} className="hover:underline">
            {name}
          </a>
        </h2>
        <p className="text-sm text-muted-foreground">
          {[department, why].filter(Boolean).join(". ")}
        </p>
        {(person.opening || person.taking === "yes") && (
          <p className="mt-1 text-sm break-words text-primary">
            {person.opening ? `Opening: ${person.opening}` : "Taking students"}
          </p>
        )}
        {papers.length > 0 ? (
          <p className="mt-2 leading-snug">
            <PaperLine paper={papers[0]} />
          </p>
        ) : summary ? (
          <p className="mt-2 line-clamp-3 leading-snug">{summary}</p>
        ) : (
          paper && <p className="mt-2 leading-snug">Wrote “{paper}”</p>
        )}
      </div>
      <StarButton professor={{ id, name, department, q: matched_terms.length ? q : "" }} />
    </li>
  );
}

/** The professors to start with, for the student's major and what they are curious about. */
export function MatchesPage({ profile }: { profile: StudentProfile }) {
  const { major, interests } = profile;
  const question = major || interests ? { major, interests } : null;
  const answer = useAnswer<typeof question, { people: Suggested[] }>("suggest", question);

  if (!question)
    return (
      <Notice title="Tell us your major first">
        Then we can suggest professors for you.{" "}
        <a href={link({ me: true })} className={underlined}>
          Fill in your profile
        </a>
      </Notice>
    );
  if (!answer || answer.status === "loading")
    return (
      <p role="status" className="text-lg text-muted-foreground">
        Finding professors for you…
      </p>
    );
  if (answer.status !== "ready")
    return <SearchIsDown retry={() => void ask("suggest", question)} />;
  const { people } = answer.data;
  const undeclared = major === UNDECLARED || !major;
  return (
    <section aria-labelledby="matches" className="max-w-2xl">
      <h1 id="matches" className="font-display text-3xl font-bold tracking-tight">
        {people.length === 5 ? "Five professors" : "Professors"} to start with
      </h1>
      <p className="mt-2 text-lg text-muted-foreground">
        {interests
          ? `Picked for “${interests}”${undeclared ? "" : ` and your major, ${major}`}.`
          : undeclared
            ? "A mix from all over UCI, since you haven’t picked a major or a topic."
            : `Picked from the departments that fit ${major}.`}{" "}
        Open one to see their work and a draft email.
      </p>
      <ul className="mt-6 border-t">
        {people.map((person) => (
          <Card key={person.id} person={person} q={interests} />
        ))}
      </ul>
      <div className="mt-6 flex flex-wrap items-center gap-2">
        <Button asChild size="lg">
          <a href={link({})}>Search for a topic</a>
        </Button>
        <Button asChild size="lg" variant="ghost" className="text-muted-foreground">
          <a href={link({ me: true })}>{interests ? "Change my profile" : "Add what I’m curious about"}</a>
        </Button>
      </div>
    </section>
  );
}
