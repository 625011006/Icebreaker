"use client";

import { setOutreachInAccount, useAccount } from "./account";
import { browserList } from "./browser-list";
import { OUTREACH_KEY } from "./browser-storage";
import { type Outreach, parseOutreach } from "./outreach-steps";
import { hasAccounts } from "./supabase/keys";

/** Emails marked as sent in this browser. With accounts, only those from before. */
const inBrowser = browserList(OUTREACH_KEY, parseOutreach);

export const useBrowserOutreach = inBrowser.useList;
export const setBrowserOutreach = inBrowser.set;

function setInBrowser(id: string, next: Outreach | null) {
  const others = inBrowser.get().filter((o) => o.id !== id);
  inBrowser.set(next ? [next, ...others] : others);
}

const useAccountOutreach = () => useAccount().outreach;
export const useOutreach = hasAccounts ? useAccountOutreach : useBrowserOutreach;
/** Professors that several students emailed this week. Unknown without accounts. */
export const useBusy = () => useAccount().busy;
/** Adds or changes what is known about one professor. Null removes it. */
export const setOutreach = hasAccounts ? setOutreachInAccount : setInBrowser;
