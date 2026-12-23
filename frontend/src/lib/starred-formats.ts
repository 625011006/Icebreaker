"use client";

import { toggleFormatInAccount, useAccount } from "./account";
import { browserList } from "./browser-list";
import { FORMATS_KEY, parseFormats } from "./browser-storage";
import { hasAccounts } from "./supabase/keys";

/** Names of starred email formats in this browser. With accounts, only those from before. */
const inBrowser = browserList(FORMATS_KEY, parseFormats);

export const useBrowserFormats = inBrowser.useList;
export const setBrowserFormats = inBrowser.set;

function toggleInBrowser(name: string) {
  const before = inBrowser.get();
  inBrowser.set(
    before.includes(name) ? before.filter((n) => n !== name) : [name, ...before],
  );
}

/** Newest first. */
const useAccountFormats = () => useAccount().formats;
export const useStarredFormats = hasAccounts ? useAccountFormats : useBrowserFormats;
export const toggleFormat = hasAccounts ? toggleFormatInAccount : toggleInBrowser;

/** "two sentences" as students see it. */
export const formatTitle = (name: string) => name.charAt(0).toUpperCase() + name.slice(1);
