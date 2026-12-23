import type { Person } from "./api";
import { supabaseInBrowser } from "./supabase/browser";

/** What students see of a claimed profile. Empty parts are left out. */
export type ProfileShown = {
  taking: "" | "yes" | "no";
  title: string;
  about: string;
  looking_for: string;
  contact: string;
  opening: string;
  updated_at: string;
};

/** What a professor fills in. `correction` goes to the owner only. */
export type Claim = Omit<ProfileShown, "updated_at"> & { hidden: boolean; correction: string };

/** `person` is null when the visitor isn't a listed professor, `claim` until they save. */
export type Listing = {
  person: Person | null;
  email: string;
  claim: (Claim & { updated_at: string }) | null;
};

/** The longest each text may be, the same as in supabase/migrations. */
export const LONGEST = {
  title: 200,
  about: 1000,
  looking_for: 600,
  contact: 400,
  opening: 280,
  correction: 1000,
};

/** False if it wasn't saved. The database refuses anyone else's address. */
export async function saveClaim(email: string, claim: Claim): Promise<boolean> {
  const { error } = await supabaseInBrowser()
    .from("professor_profiles")
    .upsert({ email, ...claim }, { onConflict: "email" });
  return !error;
}
