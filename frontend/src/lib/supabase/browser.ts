import { createBrowserClient } from "@supabase/ssr";
import { SUPABASE_KEY, SUPABASE_URL } from "./keys";

/** The browser's one client. Row level security limits it to the student's own rows. */
export const supabaseInBrowser = () =>
  createBrowserClient(SUPABASE_URL, SUPABASE_KEY, {
    global: {
      // Lets a save finish when the page is closed. Browsers allow this up to 64 KB.
      fetch: (input, init) =>
        fetch(input, {
          ...init,
          keepalive: typeof init?.body === "string" && init.body.length < 20_000,
        }),
    },
  });
