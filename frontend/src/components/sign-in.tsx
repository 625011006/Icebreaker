"use client";

import { useState } from "react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { supabaseInBrowser } from "@/lib/supabase/browser";
import { SUPABASE_KEY, SUPABASE_URL } from "@/lib/supabase/keys";
import { WhatIsKept } from "./what-is-kept";

/** Asks Supabase first, because Google's page would only show a bare error. */
async function problemWithSignIn(): Promise<string> {
  try {
    const reply = await fetch(new URL("/auth/v1/settings", SUPABASE_URL), {
      headers: { apikey: SUPABASE_KEY },
    });
    if (reply.ok)
      return (await reply.json()).external?.google
        ? ""
        : "Google sign-in isn’t turned on in Supabase yet.";
  } catch {
    // Not reachable: the same message fits.
  }
  return "Sign-in can’t be reached right now. Try again in a few minutes.";
}

const FAILED = "Signing in didn’t work. Please try again.";

/** `next` is the page to open afterwards. */
export function SignIn({ next, failed }: { next: string; failed: boolean }) {
  const [problem, setProblem] = useState(failed ? FAILED : "");
  const [busy, setBusy] = useState(false);

  async function signIn() {
    setBusy(true);
    setProblem("");
    let found = await problemWithSignIn();
    if (!found) {
      const back = new URL("/auth/callback", window.location.origin);
      back.searchParams.set("next", next);
      const { error } = await supabaseInBrowser().auth.signInWithOAuth({
        provider: "google",
        options: { redirectTo: back.href },
      });
      if (!error) return; // the browser is on its way to Google
      found = FAILED;
    }
    setProblem(found);
    setBusy(false);
  }

  return (
    <main className="mx-auto max-w-md px-5 py-16 lg:py-28">
      <p className="font-display text-xl font-bold">IceBreaker</p>
      <h1 className="mt-10 font-display text-3xl font-bold tracking-tight">
        Find a UCI professor to do research with
      </h1>
      <p className="mt-3 text-lg text-muted-foreground">
        Search by topic, see whose papers match, and start on a first email.
      </p>
      <Button size="lg" className="mt-8 w-full" disabled={busy} onClick={signIn}>
        Continue with Google
      </Button>
      {problem && (
        <Alert variant="destructive" className="mt-4">
          <AlertDescription className="text-destructive">{problem}</AlertDescription>
        </Alert>
      )}
      <div className="mt-10 border-t pt-6">
        <WhatIsKept />
      </div>
    </main>
  );
}
