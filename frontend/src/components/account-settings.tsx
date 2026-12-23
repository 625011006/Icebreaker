"use client";

import { useState } from "react";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { hasUnsentDrafts, sendDrafts } from "@/lib/account";
import { supabaseInBrowser } from "@/lib/supabase/browser";
import { WhatIsKept } from "./what-is-kept";

/** Ends the session in this browser only, and drops everything kept in memory. */
async function leave() {
  await supabaseInBrowser().auth.signOut({ scope: "local" });
  // A full page load, because a soft one would keep the account in memory.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/");
}

/** Who is signed in, what is kept, and the way out. */
export function AccountSettings({ email }: { email: string }) {
  const [problem, setProblem] = useState("");

  async function signOut() {
    await sendDrafts();
    if (hasUnsentDrafts())
      return setProblem(
        "Your last edit isn’t in your account yet. Check your connection and try again.",
      );
    await leave();
  }

  async function deleteAccount() {
    const { error } = await supabaseInBrowser().rpc("delete_my_account");
    if (error)
      return setProblem("Your account wasn’t deleted. Please try again.");
    await leave();
  }

  return (
    <section aria-labelledby="account" className="space-y-4 border-t pt-6">
      <div>
        <h2 id="account" className="font-semibold">
          Account
        </h2>
        <p className="break-words text-muted-foreground">Signed in as {email}</p>
      </div>
      <WhatIsKept />
      <div className="flex flex-wrap gap-2 pt-2">
        <Button onClick={signOut}>Sign out</Button>
        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button variant="ghost" className="text-destructive">
              Delete account
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Delete your account?</AlertDialogTitle>
              <AlertDialogDescription>
                This deletes your profile, your resume, your saved professors, your drafts, the
                emails you marked as sent and everything else IceBreaker keeps about you. It can’t be undone.
                If you’re a professor, your profile goes back to what UCI lists, even if
                you had hidden it.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Keep my account</AlertDialogCancel>
              <AlertDialogAction onClick={deleteAccount}>
                Delete my account
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>
      {problem && (
        <p role="alert" className="text-destructive">
          {problem}
        </p>
      )}
    </section>
  );
}
