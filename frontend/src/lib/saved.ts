"use client";

import { useSyncExternalStore } from "react";
import { toggleInAccount, useAccount } from "./account";
import { SAVED_KEY, type SavedProfessor, parseSaved, store } from "./browser-storage";
import { hasAccounts } from "./supabase/keys";

export type { SavedProfessor };

/** Starred professors in this browser. With accounts, only those from before. */
const NONE: SavedProfessor[] = [];
let current: SavedProfessor[] | null = null; // null until first read
const listeners = new Set<() => void>();

function read(): SavedProfessor[] {
  if (current) return current;
  try {
    current = parseSaved(localStorage.getItem(SAVED_KEY));
  } catch {
    current = NONE;
  }
  return current;
}

function changed() {
  listeners.forEach((listener) => listener());
}

function onOtherTab(event: StorageEvent) {
  if (event.key !== SAVED_KEY && event.key !== null) return;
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
export const useBrowserSaved = () =>
  useSyncExternalStore(subscribe, read, () => NONE);

export function setBrowserSaved(saved: SavedProfessor[]) {
  current = saved;
  store(SAVED_KEY, saved.length > 0 ? saved : null);
  changed();
}

function toggleInBrowser(professor: SavedProfessor) {
  const before = read();
  const without = before.filter((s) => s.id !== professor.id);
  setBrowserSaved(
    without.length < before.length ? without : [professor, ...before],
  );
}

// `hasAccounts` never changes while the site runs, so these are plain choices.
const useAccountSaved = () => useAccount().saved;
export const useSaved = hasAccounts ? useAccountSaved : useBrowserSaved;
export const toggleSaved = hasAccounts ? toggleInAccount : toggleInBrowser;
