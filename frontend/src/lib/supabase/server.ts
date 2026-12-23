import "server-only";
import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { cache } from "react";
import { SUPABASE_KEY, SUPABASE_URL, hasAccounts } from "./keys";

/** `name` is the one from Google. */
export type Student = { id: string; email: string; name: string };

/** A new one for every request, because it carries that visitor's session. */
export async function supabaseOnServer() {
  const jar = await cookies();
  return createServerClient(SUPABASE_URL, SUPABASE_KEY, {
    cookies: {
      getAll: () => jar.getAll(),
      setAll(changed) {
        try {
          changed.forEach(({ name, value, options }) =>
            jar.set(name, value, options),
          );
        } catch {
          // A page can't set cookies. src/proxy.ts has already done it.
        }
      },
    },
  });
}

/** The signed-in student, null when nobody is, "off" when the site has no accounts. */
export const getStudent = cache(async (): Promise<Student | null | "off"> => {
  if (!hasAccounts) return "off";
  // getClaims checks the token's signature. getSession would trust the cookie as is.
  const { data } = await (await supabaseOnServer()).auth.getClaims();
  if (!data) return null;
  const name: unknown = data.claims.user_metadata?.full_name;
  return {
    id: data.claims.sub,
    email: data.claims.email ?? "",
    name: typeof name === "string" ? name.trim() : "",
  };
});
