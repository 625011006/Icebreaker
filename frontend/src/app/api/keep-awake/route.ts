import { SUPABASE_KEY, SUPABASE_URL, hasAccounts } from "@/lib/supabase/keys";

export const dynamic = "force-dynamic";

/**
 * Vercel opens this a few times a day (see vercel.json), because Supabase pauses free
 * projects after a week without use. Anyone may call it: it reads and changes nothing.
 */
export async function GET() {
  if (!hasAccounts) return new Response("No accounts on this site");
  const reply = await fetch(new URL("/rest/v1/rpc/keep_awake", SUPABASE_URL), {
    method: "POST",
    headers: { apikey: SUPABASE_KEY },
  }).catch(() => null);
  if (reply?.ok) return new Response("Supabase is awake");
  console.error("Supabase didn’t answer the daily visit:", reply?.status ?? "no reply");
  return new Response("Supabase didn’t answer", { status: 502 });
}
