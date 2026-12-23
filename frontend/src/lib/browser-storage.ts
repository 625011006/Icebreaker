/**
 * What the site keeps in the browser when it has no accounts. Storage can be off,
 * for example in private windows: things then last until a reload.
 */

/** `q` is what the student was searching for, so opening one brings back its draft. */
export type SavedProfessor = {
  id: string;
  name: string;
  department: string;
  q: string;
};

export type Text = { subject: string; body: string };
/** `original` is the draft before the student's edits, when it was stored. */
export type SavedDraft = Text & { original?: Text };

export const SAVED_KEY = "saved-professors";
export const FORMATS_KEY = "starred-formats";
export const OUTREACH_KEY = "outreach";
const DRAFT = "draft|";

export const draftKey = (id: string, q: string) => `${DRAFT}${id}|${q}`;

/** An id has no "|" in it, but what the student typed can. */
export function splitDraftKey(key: string) {
  const [, professor_id, ...q] = key.split("|");
  return { professor_id, q: q.join("|") };
}

const isText = (value: unknown): value is Text =>
  typeof (value as Text)?.subject === "string" &&
  typeof (value as Text)?.body === "string";

export function parseSaved(stored: string | null): SavedProfessor[] {
  try {
    const found: unknown = JSON.parse(stored ?? "[]");
    return Array.isArray(found)
      ? found.filter((s) => typeof s?.id === "string" && typeof s?.name === "string")
      : [];
  } catch {
    return [];
  }
}

/** The names of the starred email formats. */
export function parseFormats(stored: string | null): string[] {
  try {
    const found: unknown = JSON.parse(stored ?? "[]");
    return Array.isArray(found) ? found.filter((name) => typeof name === "string") : [];
  } catch {
    return [];
  }
}

export function parseDraft(stored: string | null): SavedDraft | null {
  try {
    const found: unknown = JSON.parse(stored ?? "null");
    if (!isText(found)) return null;
    const { subject, body, original } = found as SavedDraft;
    return isText(original) ? { subject, body, original } : { subject, body };
  } catch {
    return null;
  }
}

export function readBrowserDraft(key: string): SavedDraft | null {
  try {
    return parseDraft(localStorage.getItem(key));
  } catch {
    return null;
  }
}

/** Every draft in this browser, by its key. */
export function allBrowserDrafts(): [string, SavedDraft][] {
  try {
    return Object.keys(localStorage)
      .filter((key) => key.startsWith(DRAFT))
      .flatMap((key) => {
        const draft = readBrowserDraft(key);
        return draft ? [[key, draft] as [string, SavedDraft]] : [];
      });
  } catch {
    return [];
  }
}

export function store(key: string, value: unknown) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Storage is off.
  }
}
