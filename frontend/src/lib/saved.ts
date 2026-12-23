"use client";

import { toggleInAccount, useAccount } from "./account";
import { browserList } from "./browser-list";
import { SAVED_KEY, type SavedProfessor, parseSaved } from "./browser-storage";
import { hasAccounts } from "./supabase/keys";

export type { SavedProfessor };

/** Starred professors in this browser. With accounts, only those from before. */
const inBrowser = browserList(SAVED_KEY, parseSaved);

/** Newest first. Empty on the server, which can't see the browser's storage. */
export const useBrowserSaved = inBrowser.useList;
export const setBrowserSaved = inBrowser.set;

function toggleInBrowser(professor: SavedProfessor) {
  const before = inBrowser.get();
  const without = before.filter((s) => s.id !== professor.id);
  inBrowser.set(without.length < before.length ? without : [professor, ...before]);
}

// `hasAccounts` never changes while the site runs, so these are plain choices.
const useAccountSaved = () => useAccount().saved;
export const useSaved = hasAccounts ? useAccountSaved : useBrowserSaved;
export const toggleSaved = hasAccounts ? toggleInAccount : toggleInBrowser;
