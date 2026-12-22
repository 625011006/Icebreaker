import type { NextRequest } from "next/server";
import { hasAccounts } from "@/lib/supabase/keys";
import { supabaseOnServer } from "@/lib/supabase/server";

/** Google sends students back here with a one-time code. */
export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get("code");
  let page = "/?signin=failed";
  if (hasAccounts && code) {
    const supabase = await supabaseOnServer();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) page = "/";
  }
  // Without a site name, the browser stays on the address the student is using. Online,
  // the server only knows its own inside address, which nobody else can open.
  return new Response(null, { status: 303, headers: { Location: page } });
}
