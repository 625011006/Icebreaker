import "server-only";
import type { ProfileShown } from "./claim";

/** Text in pieces. `hit` marks the words that matched. */
export type Pieces = { text: string; hit: boolean }[];

export type Paper = {
  title: Pieces;
  year: number | null;
  url: string;
  words: string[];
};

export type Person = {
  id: string;
  name: string;
  title: string;
  department: string;
  school: string;
  profile_url: string;
};

export type Matched = Person & { matched_terms: string[]; papers: Paper[] };

export type School = { name: string; departments: string[] };

export type SearchResult = {
  /** How many professors there are, and how many of them have papers. */
  total: number;
  with_papers: number;
  schools: School[];
  matching: number;
  /** How long the whole list is. `people` is the first part of it. */
  listed: number;
  /** Those who match, or everyone when nobody does. */
  people: (Person & Partial<Matched> & { taking: "" | "yes" | "no"; opening: string })[];
  /** How many of them take students or have an opening. Not narrowed by `only`. */
  counts: { taking: number; opening: number };
};

/** A professor to start with. `summary` is about their work, or else `paper` is a title. */
export type Suggested = Matched & {
  summary: string;
  paper: string;
  taking: "" | "yes" | "no";
  opening: string;
};

/** An email in one format. The name is also what is stored when a student stars it. */
export type Format = { name: string; subject: string; body: string };

/** A format filled in for a made-up professor. `good_for` completes "Good for ...". */
export type FormatExample = Format & { good_for: string };

export type Draft = {
  to: string;
  /** The same email in every format, in a random order. */
  formats: Format[];
  warning: string;
  paper: (Paper & { abstract: string }) | null;
};

export type ProfessorDetail = Matched & {
  summary: string;
  summary_paper: string;
  draft: Draft;
  /** What the professor says about themselves, once they claimed their profile. */
  profile: ProfileShown | null;
};

/** start.py or Vercel passes the address. The fallback fits `python3 -m backend.api.server`. */
const API = (process.env.ICEBREAKER_API ?? "http://127.0.0.1:8000").replace(/\/$/, "");

/** The matching engine's answer, 404 when there is no such professor, or 503. */
export async function ask(what: "search" | "professor" | "formats" | "listing" | "suggest", question: unknown): Promise<Response> {
  try {
    const reply = await fetch(`${API}/api/${what}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(question),
      cache: "no-store",
    });
    if (reply.ok || reply.status === 404)
      return Response.json(await reply.json(), { status: reply.status });
    console.error(`The matching engine answered ${reply.status}.`);
  } catch (error) {
    console.error(
      "The matching engine can’t be reached. On your own computer, start the site with: python3 start.py",
      error,
    );
  }
  return new Response(null, { status: 503 });
}
