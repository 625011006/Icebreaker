import { createServerClient } from "@supabase/ssr";
import { type NextRequest, NextResponse } from "next/server";
import { SUPABASE_KEY, SUPABASE_URL, hasAccounts } from "@/lib/supabase/keys";

/**
 * Renews the session before a page loads, because pages can't set cookies.
 * It lets everyone through: the page itself decides who may see it.
 */
export async function proxy(request: NextRequest) {
  let response = NextResponse.next({ request });
  if (!hasAccounts) return response;
  const supabase = createServerClient(SUPABASE_URL, SUPABASE_KEY, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll(changed, headers) {
        changed.forEach(({ name, value }) => request.cookies.set(name, value));
        response = NextResponse.next({ request });
        changed.forEach(({ name, value, options }) =>
          response.cookies.set(name, value, options),
        );
        Object.entries(headers).forEach(([name, value]) =>
          response.headers.set(name, value),
        );
      },
    },
  });
  await supabase.auth.getClaims();
  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|icon.svg|auth/callback).*)"],
};
