"use client";

import { useSyncExternalStore } from "react";

/**
 * Saved professors live in this browser only, because the site has no accounts.
 * `q` is what the student was searching for, so opening a saved professor brings
 * back the same draft, with their edits.
 */
export type SavedProfessor = {
  id: string;
  name: string;
  department: string;
  q: string;
};

const KEY = "saved-professors";
const NONE: SavedProfessor[] = [];

let current: SavedProfessor[] | null = null; // null until first read
const listeners = new Set<() => void>();

function read(): SavedProfessor[] {
  if (current) return current;
  try {
    const found: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    current = Array.isArray(found)
      ? found.filter((s) => typeof s?.id === "string" && typeof s?.name === "string")
      : NONE;
  } catch {
    current = NONE;
  }
  return current;
}

function changed() {
  listeners.forEach((listener) => listener());
}

function onOtherTab(event: StorageEvent) {
  if (event.key !== KEY && event.key !== null) return;
  current = null;
  changed();
}

function subscribe(listener: () => void) {
  if (listeners.size === 0) window.addEventListener("storage", onOtherTab);
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0) window.removeEventListener("storage", onOtherTab);
  };
}

/** Newest first. Empty on the server, which can't see the browser's storage. */
export const useSaved = () => useSyncExternalStore(subscribe, read, () => NONE);

export function toggleSaved(professor: SavedProfessor) {
  const before = read();
  const without = before.filter((s) => s.id !== professor.id);
  current = without.length < before.length ? without : [professor, ...before];
  try {
    localStorage.setItem(KEY, JSON.stringify(current));
  } catch {
    // Storage is off, for example in a private window: it lasts until a reload.
  }
  changed();
}
