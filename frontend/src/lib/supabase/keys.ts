/** The two public Supabase settings, from frontend/.env.local. */
export const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL?.trim() ?? "";
export const SUPABASE_KEY =
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY?.trim() ?? "";

/** Without them the site has no accounts, and keeps everything in the browser. */
export const hasAccounts = SUPABASE_URL !== "" && SUPABASE_KEY !== "";

/** Older projects have keys that are tokens. The secret one says "service_role". */
function role(key: string): string {
  try {
    return JSON.parse(atob(key.split(".")[1])).role;
  } catch {
    return "";
  }
}

/**
 * What is wrong with the settings, or "". Checked when the site starts, because
 * both are sent to every visitor's browser and the secret key must never be.
 */
export function settingsProblem(url: string, key: string): string {
  if (!url && !key) return "";
  if (key.startsWith("sb_secret_") || role(key) === "service_role")
    return (
      "That is the SECRET key. It can read and change everything, and this setting " +
      "is sent to every visitor. Replace it with the publishable key, which starts " +
      "with sb_publishable_."
    );
  if (!url) return "NEXT_PUBLIC_SUPABASE_URL is empty.";
  if (!key) return "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY is empty.";
  if (!key.startsWith("sb_publishable_") && role(key) !== "anon")
    return "The publishable key looks wrong. It starts with sb_publishable_.";
  // A project made on supabase.com, or one running on this computer.
  if (
    !/^https:\/\/[a-z0-9]+\.supabase\.co\/?$/.test(url) &&
    !/^http:\/\/(localhost|127\.0\.0\.1):\d+\/?$/.test(url)
  )
    return "The address looks wrong. It looks like https://abcdefgh.supabase.co.";
  return "";
}
