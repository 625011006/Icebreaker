/** What the site records. Keep it true to supabase/migrations. */
export function WhatIsKept() {
  return (
    <div className="space-y-3 text-sm text-muted-foreground">
      <p>IceBreaker keeps:</p>
      <ul className="list-disc space-y-1 pl-5">
        <li>your name, email address and picture from Google, and when you sign in</li>
        <li>what you put in your profile: your name, major, year, interests, settings, resume and what you write about yourself</li>
        <li>professors you star and drafts you save or edit, with the topic you searched for</li>
        <li>which professors you mark as emailed, when, and whether they replied</li>
        <li>the email formats you star</li>
        <li>how many searches you make and drafts you open each day</li>
        <li>if you’re a professor, what you write in your professor profile</li>
      </ul>
      <p>
        The person who runs IceBreaker can see all of this. Other students can’t,
        except that they see when several students emailed the same professor in a week.
        If you’re a professor, everyone who signs in can read your professor profile.
        Your other searches aren’t recorded, and IceBreaker can’t read or send
        your email. You can delete your account at any time.
      </p>
      <p>
        Like most websites, the companies that run our servers may briefly log visits,
        with your internet address but not what you search for.
      </p>
    </div>
  );
}
