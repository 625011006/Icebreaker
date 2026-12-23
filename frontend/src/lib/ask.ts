"use client";

import { useEffect, useSyncExternalStore } from "react";

/** `before` is the last answer of the same kind, to show until the new one is here. */
export type Answer<Q, T> =
  | { status: "loading"; before?: { question: Q; data: T } }
  | { status: "ready"; data: T }
  | { status: "missing" | "failed" | "signed out" };

type What = "search" | "professor" | "formats" | "listing" | "suggest";
type Stored = Answer<unknown, unknown>;

const KEEP = 30; // answers, so that Back is instant and shows the same draft
const answers = new Map<string, Stored>();
/** For each kind of question, what to show while an answer is on its way. */
const loading: Record<string, Stored> = {
  search: { status: "loading" },
  professor: { status: "loading" },
  formats: { status: "loading" },
  listing: { status: "loading" },
  suggest: { status: "loading" },
};
const listeners = new Set<() => void>();

function set(key: string, answer: Stored) {
  answers.delete(key); // so the newest is last
  answers.set(key, answer);
  if (answers.size > KEEP) answers.delete(answers.keys().next().value!);
  listeners.forEach((listener) => listener());
}

const keyOf = (what: string, question: unknown) => `${what} ${JSON.stringify(question)}`;

/** Asks the server, again if it failed before. */
export async function ask(what: What, question: unknown) {
  const key = keyOf(what, question);
  set(key, loading[what]);
  try {
    const reply = await fetch(`/api/${what}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(question),
    });
    if (reply.ok) {
      const data: unknown = await reply.json();
      loading[what] = { status: "loading", before: { question, data } };
      set(key, { status: "ready", data });
    } else
      set(key, {
        status:
          reply.status === 404 ? "missing" : reply.status === 401 ? "signed out" : "failed",
      });
  } catch {
    set(key, { status: "failed" });
  }
}

/** Drops old lists and professors, after a change to one. What is on screen stays until asked again. */
export function forgetProfessors() {
  for (const key of [...answers.keys()])
    if (/^(search|professor|suggest) /.test(key)) answers.delete(key);
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

/** The answer to a question, asked once. Null while there is nothing to ask. */
export function useAnswer<Q, T>(
  what: What,
  question: Q | null,
): Answer<Q, T> | null {
  const key = question && keyOf(what, question);
  const answer = useSyncExternalStore(
    subscribe,
    () => (key ? (answers.get(key) ?? loading[what]) : null),
    () => null,
  );
  useEffect(() => {
    if (key && !answers.has(key)) void ask(what, JSON.parse(key.slice(what.length + 1)));
  }, [what, key]);
  return answer as Answer<Q, T> | null;
}
