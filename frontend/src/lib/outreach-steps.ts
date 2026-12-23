/** What a student marks about an email they sent, and when to suggest a follow-up. */

export const STATUSES = {
  sent: "Waiting for a reply",
  replied: "They replied",
  meeting: "Meeting booked",
} as const;
export type Status = keyof typeof STATUSES;

/** Days are written as "2026-12-23". `remind_on` is null when there is no reminder. */
export type Outreach = {
  id: string;
  name: string;
  department: string;
  q: string;
  status: Status;
  sent_on: string;
  remind_on: string | null;
};

const DAYS_TO_WAIT = 7;

/** Today where the student is, not in UTC, which is already tomorrow in the evening. */
export function today(now = new Date()): string {
  const two = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}

/** The day to follow up on something from `day`. */
export function weekAfter(day: string): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + DAYS_TO_WAIT);
  return date.toISOString().slice(0, 10);
}

export const isDue = ({ status, remind_on }: Outreach, day = today()) =>
  status === "sent" && remind_on !== null && remind_on <= day;

/** "Dec 23", or "Dec 23, 2025" in another year. */
export function shortDay(day: string, now = today()): string {
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "UTC",
    month: "short",
    day: "numeric",
    ...(day.slice(0, 4) !== now.slice(0, 4) && { year: "numeric" }),
  }).format(new Date(`${day}T00:00:00Z`));
}

/** Those to follow up on first, then the newest. */
export const inOrder = (list: Outreach[], day = today()) =>
  [...list].sort(
    (a, b) =>
      Number(isDue(b, day)) - Number(isDue(a, day)) || b.sent_on.localeCompare(a.sent_on),
  );

const DAY = /^\d{4}-\d{2}-\d{2}$/;

export function parseOutreach(stored: string | null): Outreach[] {
  try {
    const found: unknown = JSON.parse(stored ?? "[]");
    return Array.isArray(found)
      ? found.filter(
          (o) =>
            typeof o?.id === "string" &&
            typeof o?.name === "string" &&
            Object.hasOwn(STATUSES, o?.status) &&
            DAY.test(o?.sent_on) &&
            (o?.remind_on === null || DAY.test(o?.remind_on)),
        )
      : [];
  } catch {
    return [];
  }
}
