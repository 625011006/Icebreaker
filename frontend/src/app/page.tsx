import Link from "next/link";
import { Notice, Offline } from "@/components/notice";
import { PaperLine } from "@/components/paper-line";
import { SearchForm } from "@/components/search-form";
import { type Matched, type Person, one, searchProfessors } from "@/lib/api";

const TOP = 5;

const address = (person: Person, interest: string) =>
  `/professors/${encodeURIComponent(person.id)}` +
  (interest ? `?${new URLSearchParams({ q: interest })}` : "");

/** The first of someone's titles, plus the department when it doesn't say so. */
function place({ title, department }: Person) {
  const first = title.split(";")[0].trim();
  return first.includes(department)
    ? first
    : [first, department].filter(Boolean).join(", ");
}

function MatchRow({ match, interest }: { match: Matched; interest: string }) {
  return (
    <li className="grid gap-x-10 gap-y-3 border-t border-line py-6 md:grid-cols-[17rem_1fr]">
      <div>
        <h3 className="font-display text-xl font-semibold">{match.name}</h3>
        <p className="mt-1 text-sm text-muted">{place(match)}</p>
        <Link
          href={address(match, interest)}
          className="mt-3 inline-block rounded-md border border-action px-4 py-2 text-sm font-semibold text-action hover:bg-action hover:text-on-action"
        >
          Draft an email<span className="sr-only"> to {match.name}</span>
        </Link>
      </div>
      <div>
        <p className="text-sm text-muted">
          Mentions {match.matched_terms.join(", ")}
        </p>
        {match.papers.length > 0 ? (
          <ul className="mt-2 space-y-2 leading-snug">
            {match.papers.map((paper, i) => (
              <li key={i}>
                <PaperLine paper={paper} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-muted">
            Only the name or department matches, not a paper.
          </p>
        )}
      </div>
    </li>
  );
}

function PersonList({
  people,
  interest,
}: {
  people: Person[];
  interest: string;
}) {
  return (
    <ul className="grid gap-x-10 sm:grid-cols-2">
      {people.map((person) => (
        <li key={person.id} className="border-t border-line py-3">
          <Link
            href={address(person, interest)}
            className="font-medium hover:underline"
          >
            {person.name}
          </Link>
          <p className="text-sm text-muted">{place(person)}</p>
        </li>
      ))}
    </ul>
  );
}

const SECTION = "font-display text-2xl font-bold";
const TOGGLE = "cursor-pointer py-4 font-semibold text-action";

export default async function Home({ searchParams }: PageProps<"/">) {
  const params = await searchParams;
  const interest = one(params.q);
  const school = one(params.school);
  const department = one(params.department);
  const found = await searchProfessors({ interest, school, department });

  if (!found || found === "offline") return <Offline />;

  const { matches, others } = found;
  const rest = matches.slice(TOP);

  return (
    <main className="space-y-12 pt-6">
      <SearchForm
        interest={interest}
        school={school}
        department={department}
        schools={found.schools}
      />

      {found.with_papers === 0 && (
        <Notice title="The papers aren’t on this computer yet">
          Until they are, a search can only match names and departments. The
          project guide explains how to download them, under “How to run
          everything”.
        </Notice>
      )}

      {matches.length > 0 && (
        <section>
          <h2 className={`${SECTION} mb-5`}>
            {matches.length > TOP
              ? `Top ${TOP} matches`
              : matches.length === 1
                ? "1 match"
                : `${matches.length} matches`}
          </h2>
          <ol>
            {matches.slice(0, TOP).map((match) => (
              <MatchRow key={match.id} match={match} interest={interest} />
            ))}
          </ol>
          {rest.length > 0 && (
            <details className="border-t border-line">
              <summary className={TOGGLE}>
                Show {rest.length} lower-ranked{" "}
                {rest.length === 1 ? "match" : "matches"}
              </summary>
              <ol>
                {rest.map((match) => (
                  <MatchRow key={match.id} match={match} interest={interest} />
                ))}
              </ol>
            </details>
          )}
        </section>
      )}

      {interest && matches.length === 0 && (
        <Notice title="No professor’s papers use those words">
          Try other words for the same topic, or the name of a method or
          object. “Glaciers” finds more than “cold places”.
        </Notice>
      )}

      {others.length > 0 &&
        (matches.length > 0 ? (
          <details className="border-t border-line">
            <summary className={TOGGLE}>
              Show {others.length} professors without a match
            </summary>
            <PersonList people={others} interest={interest} />
          </details>
        ) : (
          <section>
            <h2 className={`${SECTION} mb-5`}>
              {others.length === found.total
                ? `All ${found.total} professors`
                : `${others.length} professors`}
            </h2>
            <PersonList people={others} interest={interest} />
          </section>
        ))}
    </main>
  );
}
