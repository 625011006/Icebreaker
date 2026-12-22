import { saveDraftToAccount } from "./account";
import { type SavedDraft, store } from "./browser-storage";
import { hasAccounts } from "./supabase/keys";

/** Keeps a draft in the student's account, or in the browser without accounts. */
export function saveDraft(key: string, draft: SavedDraft | null) {
  if (hasAccounts) saveDraftToAccount(key, draft);
  else store(key, draft);
}
