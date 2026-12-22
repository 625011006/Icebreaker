import "server-only";
import { cache } from "react";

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
  total: number;
  with_papers: number;
  schools: School[];
  matches: Matched[];
  others: Person[];
};

export type Draft = {
  to: string;
  subject: string;
  body: string;
  /** The same email in other formats, for "Try another format". */
  others: { subject: string; body: string }[];
  warning: string;
  paper: (Paper & { abstract: string }) | null;
};

export type ProfessorDetail = Matched & {
  summary: string;
  summary_paper: string;
  draft: Draft;
};

/** start.py passes the address. The fallback fits `python3 -m backend.api.server`. */
const API = process.env.ICEBREAKER_API ?? "http://127.0.0.1:8000";

/** "offline" when the Python side isn't running, null when nothing was found. */
async function get<T>(
  path: string,
  query: Record<string, string>,
): Promise<T | "offline" | null> {
  let reply: Response;
  try {
    reply = await fetch(`${API}${path}?${new URLSearchParams(query)}`, {
      cache: "no-store",
    });
  } catch {
    return "offline";
  }
  if (reply.status === 404) return null;
  if (!reply.ok) throw new Error(`The matching engine answered ${reply.status}`);
  return reply.json();
}

export const searchProfessors = (query: {
  interest: string;
  school: string;
  department: string;
}) => get<SearchResult>("/api/professors", query);

/** Cached for one page view, because the page and its title both ask for it. */
export const getProfessor = cache((id: string, interest: string) =>
  get<ProfessorDetail>(`/api/professors/${encodeURIComponent(id)}`, {
    interest,
  }),
);

/** One value from the address bar, where a name can appear more than once. */
export const one = (value: string | string[] | undefined) =>
  (Array.isArray(value) ? value[0] : value)?.trim() ?? "";
