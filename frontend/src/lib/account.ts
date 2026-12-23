"use client";

import { useSyncExternalStore } from "react";
import { type SavedDraft, type SavedProfessor, draftKey, splitDraftKey } from "./browser-storage";
import type { Outreach } from "./outreach-steps";
import { type StudentProfile, fromHex, toHex } from "./student-profile";
import { supabaseInBrowser } from "./supabase/browser";

/** The file's name and date, without the file. */
export type Resume = { name: string; uploaded_at: string };

/**
 * What a signed-in student has saved, loaded once and then kept in step with
 * their account. Every change shows at once and is sent in the background.
 */
export type Account = {
  status: "loading" | "ready" | "failed";
  saved: SavedProfessor[]; // newest first
  drafts: ReadonlyMap<string, SavedDraft>;
  formats: string[]; // names of starred email formats, newest first
  outreach: Outreach[]; // emails marked as sent
  busy: string[]; // ids of professors that several students emailed this week
  /** What the student said about themselves. Null until they answered or skipped the welcome. */
  profile: StudentProfile | null;
  /** False until the owner has made the table for profiles. */
  hasProfiles: boolean;
  resume: Resume | null;
  /** What to tell the student when a change didn't reach the account. */
  problem: string;
};

const EMPTY: Account = { status: "loading", saved: [], drafts: new Map(), formats: [], outreach: [], busy: [], profile: null, hasProfiles: false, resume: null, problem: "" };
const PROFILE = "name, school, major, year, interests, about, fill_drafts, follow_up_days";
const NOT_SAVED = "Your last change isn’t in your account yet.";
/** What Supabase answers until the owner has run the newest file in supabase/migrations. */
const NO_TABLE = ["PGRST205", "42P01"];
const WAIT = 500; // milliseconds without typing before a draft is sent

let account = EMPTY;
let user = ""; // whose account it is
let clicks: Promise<unknown> = Promise.resolve(); // so quick clicks arrive in order
let timer: ReturnType<typeof setTimeout> | undefined;
let sending: Promise<void> | null = null;
const unsent = new Map<string, SavedDraft | null>(); // null means delete it
const listeners = new Set<() => void>();

function set(change: Partial<Account>) {
  account = { ...account, ...change };
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export const useAccount = () =>
  useSyncExternalStore(subscribe, () => account, () => EMPTY);

/** Loads the account the first time, and again after `reload` or a new sign-in. */
export async function openAccount(id: string, reload = false) {
  if (id === user && !reload) return;
  if (id !== user) unsent.clear();
  user = id;
  set(EMPTY);
  const supabase = supabaseInBrowser();
  const [saved, drafts, formats, outreach, busy, profile, resume] = await Promise.all([
    supabase
      .from("saved_professors")
      .select("id:professor_id, name, department, q")
      .order("saved_at", { ascending: false }),
    supabase
      .from("drafts")
      .select("professor_id, q, subject, body, original_subject, original_body")
      .order("updated_at", { ascending: false }),
    supabase
      .from("starred_formats")
      .select("format")
      .order("starred_at", { ascending: false }),
    supabase
      .from("outreach")
      .select("id:professor_id, name, department, q, status, sent_on, remind_on"),
    supabase.rpc("busy_professors"),
    supabase.from("student_profiles").select(PROFILE).maybeSingle<StudentProfile>(),
    supabase.from("student_resumes").select("name, uploaded_at").maybeSingle<Resume>(),
  ]);
  if (user !== id) return;
  // Without the newer tables the rest still works, and only what they hold can't be saved.
  const newerFailed = [formats, outreach, profile, resume].some(
    ({ error }) => error && !NO_TABLE.includes(error.code),
  );
  if (saved.error || drafts.error || newerFailed) return set({ status: "failed" });
  set({
    status: "ready",
    saved: saved.data,
    formats: (formats.data ?? []).map((row) => row.format),
    outreach: outreach.data ?? [],
    profile: profile.data,
    hasProfiles: !profile.error,
    resume: resume.data,
    busy: busy.data ?? [], // only changes the order, so a failure stays silent
    drafts: new Map(
      drafts.data.map((row) => [
        draftKey(row.professor_id, row.q),
        {
          subject: row.subject,
          body: row.body,
          ...(row.original_body !== null && {
            original: { subject: row.original_subject ?? "", body: row.original_body },
          }),
        },
      ]),
    ),
  });
}

const starRow = ({ id, name, department, q }: SavedProfessor) => ({
  user_id: user,
  professor_id: id,
  name,
  department,
  q,
});

function draftRow(key: string, draft: SavedDraft) {
  return {
    user_id: user,
    ...splitDraftKey(key),
    subject: draft.subject,
    body: draft.body,
    original_subject: draft.original?.subject ?? null,
    original_body: draft.original?.body ?? null,
    updated_at: new Date().toISOString(),
  };
}

export function toggleInAccount(professor: SavedProfessor) {
  if (account.status !== "ready") return;
  const before = account.saved;
  const without = before.filter((s) => s.id !== professor.id);
  const adding = without.length === before.length;
  set({ saved: adding ? [professor, ...before] : without, problem: "" });
  const row = starRow(professor);
  clicks = clicks.then(async () => {
    const table = supabaseInBrowser().from("saved_professors");
    const { error } = await (adding
      ? table.upsert(row, { onConflict: "user_id,professor_id", ignoreDuplicates: true })
      : table.delete().match({ user_id: row.user_id, professor_id: row.professor_id }));
    if (!error || user !== row.user_id) return;
    // Put this one star back the way it was, and leave later clicks alone.
    const others = account.saved.filter((s) => s.id !== professor.id);
    set({
      saved: adding ? others : [professor, ...others],
      problem: `Couldn’t ${adding ? "save" : "remove"} ${professor.name}. Check your connection and try again.`,
    });
  });
}

export function toggleFormatInAccount(format: string) {
  if (account.status !== "ready") return;
  const before = account.formats;
  const adding = !before.includes(format);
  set({
    formats: adding ? [format, ...before] : before.filter((name) => name !== format),
    problem: "",
  });
  const row = { user_id: user, format };
  clicks = clicks.then(async () => {
    const table = supabaseInBrowser().from("starred_formats");
    const { error } = await (adding
      ? table.upsert(row, { onConflict: "user_id,format", ignoreDuplicates: true })
      : table.delete().match(row));
    if (!error || user !== row.user_id) return;
    const others = account.formats.filter((name) => name !== format);
    set({
      formats: adding ? others : [format, ...others],
      problem: NO_TABLE.includes(error.code)
        ? "Starred formats aren’t turned on yet. Please try again another day."
        : `Couldn’t ${adding ? "star" : "unstar"} that format. Check your connection and try again.`,
    });
  });
}

const outreachRow = ({ id, status, sent_on, remind_on, ...professor }: Outreach) => ({
  ...starRow({ id, ...professor }),
  status,
  sent_on,
  remind_on,
});

/** Adds or changes what is known about one professor. Null removes it. */
export function setOutreachInAccount(id: string, next: Outreach | null) {
  if (account.status !== "ready") return;
  const before = account.outreach.find((o) => o.id === id) ?? null;
  const others = () => account.outreach.filter((o) => o.id !== id);
  set({ outreach: next ? [next, ...others()] : others(), problem: "" });
  const row = next && outreachRow(next);
  const owner = user;
  clicks = clicks.then(async () => {
    if (user !== owner) return;
    const table = supabaseInBrowser().from("outreach");
    const { error } = await (row
      ? table.upsert(row, { onConflict: "user_id,professor_id" })
      : table.delete().match({ user_id: owner, professor_id: id }));
    if (!error || user !== owner) return;
    // Put it back the way it was, unless it was changed again meanwhile.
    const now = account.outreach.find((o) => o.id === id) ?? null;
    set({
      ...(now === next && { outreach: before ? [before, ...others()] : others() }),
      problem: NO_TABLE.includes(error.code)
        ? "Keeping track of emails isn’t turned on yet. Please try again another day."
        : "Your last change wasn’t saved. Check your connection and try again.",
    });
  });
}

const sameDraft = (a: SavedDraft | null = null, b: SavedDraft | null = null) =>
  a?.subject === b?.subject &&
  a?.body === b?.body &&
  a?.original?.subject === b?.original?.subject &&
  a?.original?.body === b?.original?.body;

export function saveDraftToAccount(key: string, draft: SavedDraft | null) {
  if (account.status !== "ready" || sameDraft(account.drafts.get(key), draft)) return;
  const drafts = new Map(account.drafts);
  if (draft) drafts.set(key, draft);
  else drafts.delete(key);
  unsent.set(key, draft);
  set({ drafts });
  clearTimeout(timer);
  timer = setTimeout(sendDrafts, WAIT);
}

/** Sends drafts that are waiting. Those that fail stay in line for the next try. */
export function sendDrafts(): Promise<void> {
  clearTimeout(timer);
  sending ??= sendAll().finally(() => {
    sending = null;
  });
  return sending;
}

async function sendAll() {
  while (unsent.size > 0) {
    const [key, draft] = unsent.entries().next().value!;
    const table = supabaseInBrowser().from("drafts");
    const { error } = await (draft
      ? table.upsert(draftRow(key, draft), { onConflict: "user_id,professor_id,q" })
      : table.delete().match({ user_id: user, ...splitDraftKey(key) }));
    if (error) return set({ problem: NOT_SAVED });
    // It may have been edited again meanwhile, and then the newer text goes next.
    if (unsent.get(key) === draft) unsent.delete(key);
  }
  if (account.problem === NOT_SAVED) set({ problem: "" });
}

export const hasUnsentDrafts = () => unsent.size > 0;

/** Copies stars, drafts, starred formats and sent emails from this browser into the account. False if that failed. */
export async function addToAccount(
  saved: SavedProfessor[],
  drafts: [string, SavedDraft][],
  formats: string[],
  outreach: Outreach[],
): Promise<boolean> {
  const supabase = supabaseInBrowser();
  // What the account already has wins, so nothing in it is overwritten.
  const results = await Promise.all([
    saved.length > 0 &&
      supabase.from("saved_professors").upsert(
        // Oldest first and a moment apart, so the list keeps its order.
        saved.map((s, i) => ({
          ...starRow(s),
          saved_at: new Date(Date.now() - i * 1000).toISOString(),
        })),
        { onConflict: "user_id,professor_id", ignoreDuplicates: true },
      ),
    drafts.length > 0 &&
      supabase
        .from("drafts")
        .upsert(drafts.map(([key, draft]) => draftRow(key, draft)), {
          onConflict: "user_id,professor_id,q",
          ignoreDuplicates: true,
        }),
    formats.length > 0 &&
      supabase.from("starred_formats").upsert(
        formats.map((format, i) => ({
          user_id: user,
          format,
          starred_at: new Date(Date.now() - i * 1000).toISOString(),
        })),
        { onConflict: "user_id,format", ignoreDuplicates: true },
      ),
    outreach.length > 0 &&
      supabase.from("outreach").upsert(outreach.map(outreachRow), {
        onConflict: "user_id,professor_id",
        ignoreDuplicates: true,
      }),
  ]);
  if (results.some((result) => result && result.error)) return false;
  await openAccount(user, true);
  return account.status === "ready";
}

/** Saves the student's profile. False if that failed. */
export async function saveProfile(profile: StudentProfile): Promise<boolean> {
  const owner = user;
  const { error } = await supabaseInBrowser()
    .from("student_profiles")
    .upsert(
      { user_id: owner, ...profile, updated_at: new Date().toISOString() },
      { onConflict: "user_id" },
    );
  if (error) return false;
  if (user === owner) set({ profile });
  return true;
}

/** Goes on without the welcome step. If saving fails, only other browsers ask again. */
export function skipWelcome(profile: StudentProfile) {
  set({ profile });
  void saveProfile(profile);
}

/** Puts a PDF in place of the resume. False if that failed. */
export async function saveResume(name: string, content: Uint8Array): Promise<boolean> {
  const owner = user;
  const resume = { name, uploaded_at: new Date().toISOString() };
  const { error } = await supabaseInBrowser()
    .from("student_resumes")
    .upsert({ user_id: owner, ...resume, content: toHex(content) }, { onConflict: "user_id" });
  if (error) return false;
  if (user === owner) set({ resume });
  return true;
}

export async function removeResume(): Promise<boolean> {
  const { error } = await supabaseInBrowser()
    .from("student_resumes")
    .delete()
    .eq("user_id", user);
  if (error) return false;
  set({ resume: null });
  return true;
}

/** The resume itself, which is only loaded when it is asked for. Null if that failed. */
export async function loadResume(): Promise<Blob | null> {
  const { data } = await supabaseInBrowser()
    .from("student_resumes")
    .select("content")
    .maybeSingle<{ content: string }>();
  return data && new Blob([fromHex(data.content)], { type: "application/pdf" });
}

/** Adds one to today's count of searches or opened drafts. Nothing else is sent. */
export function countUse(kind: "search" | "draft") {
  // A missed count doesn't matter to the student, so a failure stays silent.
  void supabaseInBrowser().rpc("count_usage", { kind }).then(() => {});
}
