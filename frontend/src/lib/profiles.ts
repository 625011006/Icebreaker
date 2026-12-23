import "server-only";
import { ask } from "./api";
import type { Claim, Listing, ProfileShown } from "./claim";
import { departmentsFor } from "./majors";
import { hasAccounts } from "./supabase/keys";
import { supabaseOnServer } from "./supabase/server";

type Listed = { email: string } & ({ hidden: true } | ({ hidden: false } & ProfileShown));

/** What Supabase answers until the owner has run the professor profiles file. */
const NOT_SET_UP = ["PGRST202", "PGRST205", "42883", "42P01"];

const failed = (what: string, message: string) => {
  console.error(`Supabase didn’t give ${what}:`, message);
  return new Response(null, { status: 503 });
};

/**
 * Every claimed profile, or an answer to send in its place. A failure must not pass as
 * "nobody claimed anything", because that would show professors who hid themselves.
 */
async function listedProfiles(): Promise<Listed[] | Response> {
  if (!hasAccounts) return [];
  const { data, error } = await (await supabaseOnServer()).rpc("listed_profiles");
  if (!error) return data;
  return NOT_SET_UP.includes(error.code) ? [] : failed("the profiles", error.message);
}

/** Those several students emailed this week. It only changes the order, so failing is fine. */
async function busyProfessors(): Promise<string[]> {
  if (!hasAccounts) return [];
  const { data } = await (await supabaseOnServer()).rpc("busy_professors");
  return data ?? [];
}

const asText = (value: unknown) => (typeof value === "string" ? value : "");

/** What the matching engine needs to know of each claimed profile, by address. */
const choices = (listed: Listed[]) =>
  Object.fromEntries(
    listed.map((p) => [
      p.email,
      p.hidden ? { hidden: true } : { taking: p.taking, opening: p.opening },
    ]),
  );

export async function search(question: Record<string, unknown>): Promise<Response> {
  const listed = await listedProfiles();
  if (listed instanceof Response) return listed;
  return ask("search", { ...question, profiles: choices(listed) });
}

/** Professors for a major and interests. Each student gets their own pick of a department. */
export async function suggest(
  question: Record<string, unknown>,
  studentId: string,
): Promise<Response> {
  const [listed, busy] = await Promise.all([listedProfiles(), busyProfessors()]);
  if (listed instanceof Response) return listed;
  return ask("suggest", {
    interest: asText(question.interests),
    departments: departmentsFor(asText(question.major)),
    seed: studentId,
    busy,
    profiles: choices(listed),
  });
}

export async function professor(question: Record<string, unknown>): Promise<Response> {
  const [listed, reply] = await Promise.all([listedProfiles(), ask("professor", question)]);
  if (listed instanceof Response) return listed;
  if (!reply.ok) return reply;
  const found = await reply.json();
  const profile = listed.find((p) => p.email === asText(found.draft?.to).trim().toLowerCase());
  if (profile?.hidden) return Response.json({ error: "not found" }, { status: 404 });
  return Response.json({ ...found, profile: profile ?? null });
}

/** The visitor's own listing, if they are a professor, and what they said in it. */
export async function listing(): Promise<Response> {
  const nobody: Listing = { person: null, email: "", claim: null };
  if (!hasAccounts) return Response.json(nobody);
  const supabase = await supabaseOnServer();
  const { data: emails, error } = await supabase.rpc("my_professor_emails");
  if (error)
    return NOT_SET_UP.includes(error.code)
      ? Response.json(nobody)
      : failed("the visitor’s addresses", error.message);
  const reply = await ask("listing", { emails });
  if (!reply.ok) return reply;
  const found = await reply.json();
  if (!found.person) return Response.json(nobody);
  const own = await supabase
    .from("professor_profiles")
    .select("hidden, taking, title, about, looking_for, contact, opening, correction, updated_at")
    .eq("email", found.email)
    .maybeSingle<Claim & { updated_at: string }>();
  if (own.error) return failed("the visitor’s profile", own.error.message);
  return Response.json({ ...found, claim: own.data } satisfies Listing);
}
