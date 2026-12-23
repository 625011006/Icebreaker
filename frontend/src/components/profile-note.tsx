import type { ProfileShown } from "@/lib/claim";

const MONTH = new Intl.DateTimeFormat("en-US", { month: "long", year: "numeric" });

/** What a professor who claimed their profile tells students. */
export function ProfileNote({ name, profile }: { name: string; profile: ProfileShown }) {
  const parts = [
    ["Opening", profile.opening],
    ["Research", profile.about],
    ["Looking for", profile.looking_for],
    ["How to get in touch", profile.contact],
  ].filter(([, text]) => text);
  if (!profile.taking && parts.length === 0) return null;
  return (
    <section className="mt-6 rounded-lg border bg-card p-5">
      <h2 className="font-semibold">
        {profile.taking === "yes"
          ? "Taking undergraduates"
          : profile.taking === "no"
            ? "Not taking undergraduates right now"
            : `From ${name}`}
      </h2>
      {parts.length > 0 && (
        <dl className="mt-3 max-w-prose space-y-3">
          {parts.map(([label, text]) => (
            <div key={label}>
              <dt className="text-sm text-muted-foreground">{label}</dt>
              <dd className="break-words whitespace-pre-line">{text}</dd>
            </div>
          ))}
        </dl>
      )}
      <p className="mt-3 text-sm text-muted-foreground">
        Written by {name}, {MONTH.format(new Date(profile.updated_at))}
      </p>
    </section>
  );
}
