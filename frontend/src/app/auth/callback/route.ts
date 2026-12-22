import { type NextRequest, NextResponse } from "next/server";
import { pageOnThisSite } from "@/lib/links";
import { hasAccounts } from "@/lib/supabase/keys";
import { supabaseOnServer } from "@/lib/supabase/server";

/** Google sends students back here with a one-time code. */
export async function GET(request: NextRequest) {
  const { searchParams, origin } = request.nextUrl;
  const next = pageOnThisSite(searchParams.get("next"), origin);
  const code = searchParams.get("code");
  if (hasAccounts && code) {
    const supabase = await supabaseOnServer();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) return NextResponse.redirect(next);
  }
  next.searchParams.set("signin", "failed");
  return NextResponse.redirect(next);
}
