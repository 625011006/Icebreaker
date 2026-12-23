"use client";

import { SendIcon } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAccount } from "@/lib/account";
import { link } from "@/lib/links";
import { setOutreach, useBusy, useOutreach } from "@/lib/outreach";
import {
  type Outreach,
  STATUSES,
  type Status,
  isDue,
  shortDay,
  today,
  daysAfter,
} from "@/lib/outreach-steps";
import type { SavedProfessor } from "@/lib/saved";
import { hasAccounts } from "@/lib/supabase/keys";

/** Under the draft: whether the student sent it, and what came of it. */
export function OutreachTracker({ professor }: { professor: SavedProfessor }) {
  const { status, profile } = useAccount();
  const wait = profile?.follow_up_days ?? 7; // days, or 0 for no reminder
  const reminder = (sent: string) => (wait ? daysAfter(sent, wait) : null);
  const mine = useOutreach().find((o) => o.id === professor.id);
  const change = (part: Partial<Outreach>) =>
    mine && setOutreach(mine.id, { ...mine, ...part });

  if (!mine)
    return (
      <section aria-labelledby="outreach-heading" className="mt-8 rounded-lg border p-5">
        <h2 id="outreach-heading" className="font-semibold">
          Did you send it?
        </h2>
        <p className="mt-1 text-muted-foreground">
          Mark it here to keep track of replies.
          {wait > 0 &&
            ` If ${wait === 7 ? "a week goes" : "two weeks go"} by without one, IceBreaker reminds you to follow up the next time you visit.`}
        </p>
        <Button
          type="button"
          variant="outline"
          className="mt-3"
          disabled={hasAccounts && status !== "ready"}
          onClick={() => {
            const sent_on = today();
            setOutreach(professor.id, {
              ...professor,
              status: "sent",
              sent_on,
              remind_on: reminder(sent_on),
            });
          }}
        >
          <SendIcon />
          Mark as sent
        </Button>
      </section>
    );

  return (
    <section aria-labelledby="outreach-heading" className="mt-8 rounded-lg border p-5">
      <h2 id="outreach-heading" className="font-semibold">
        You emailed {mine.name}
      </h2>
      <div className="mt-3 flex flex-wrap gap-4">
        <div className="min-w-52 flex-1">
          <Label htmlFor="outreach-status" className="mb-2">
            What happened
          </Label>
          <Select
            value={mine.status}
            onValueChange={(next) => change({ status: next as Status })}
          >
            <SelectTrigger id="outreach-status" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {Object.entries(STATUSES).map(([value, label]) => (
                <SelectItem key={value} value={value}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div>
          <Label htmlFor="outreach-day" className="mb-2">
            Sent on
          </Label>
          <Input
            id="outreach-day"
            type="date"
            value={mine.sent_on}
            max={today()}
            onChange={({ target }) => {
              // Empty or half typed days don't count yet.
              if (!target.value || !target.validity.valid) return;
              change({
                sent_on: target.value,
                // No reminder stays no reminder.
                remind_on: mine.remind_on && daysAfter(target.value, wait || undefined),
              });
            }}
          />
        </div>
      </div>
      {mine.status === "sent" && (
        <div className="mt-4">
          <p className={isDue(mine) ? "" : "text-muted-foreground"}>
            {isDue(mine)
              ? "No reply yet? Professors get a lot of email, so one short, friendly follow-up is fine."
              : mine.remind_on
                ? `If you hear nothing, follow up on ${shortDay(mine.remind_on)}.`
                : "No more reminders for this one."}
          </p>
          {isDue(mine) && (
            <div className="mt-3 flex flex-wrap gap-2">
              <Button type="button" size="sm" onClick={() => change({ remind_on: null })}>
                I followed up
              </Button>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => change({ remind_on: daysAfter(today()) })}
              >
                Remind me in a week
              </Button>
            </div>
          )}
        </div>
      )}
      <Button
        type="button"
        variant="ghost"
        size="sm"
        className="mt-3 -ml-3 text-muted-foreground"
        onClick={() => setOutreach(mine.id, null)}
      >
        I didn’t send it
      </Button>
    </section>
  );
}

/** Above the draft, when this professor already got several emails this week. */
export function BusyNote({ professorId }: { professorId: string }) {
  const busy = useBusy().includes(professorId);
  const emailed = useOutreach().some((o) => o.id === professorId);
  if (!busy || emailed) return null;
  return (
    <Alert role="note" className="mt-8 p-5">
      <AlertTitle>Several students emailed them this week</AlertTitle>
      <AlertDescription>
        You may get a better answer if you wait a week or start with someone else. Save them
        for later so you don’t lose them.
      </AlertDescription>
    </Alert>
  );
}

/** On the home page, when it is time to follow up with someone. */
export function FollowUpReminder() {
  const due = useOutreach().filter((o) => isDue(o));
  if (due.length === 0) return null;
  const [first] = due;
  return (
    <Alert role="note" className="p-5">
      <AlertTitle>Time to follow up</AlertTitle>
      <AlertDescription>
        {due.length === 1
          ? `You emailed ${first.name} on ${shortDay(first.sent_on)} and haven’t marked a reply.`
          : `${due.length} professors you emailed haven’t replied, as far as you’ve marked.`}
      </AlertDescription>
      <Button asChild size="sm" className="mt-3 justify-self-start">
        <a href={link(due.length === 1 ? { q: first.q, p: first.id, list: "emailed" } : { list: "emailed" })}>
          {due.length === 1 ? "Open the email" : "See who"}
        </a>
      </Button>
    </Alert>
  );
}
