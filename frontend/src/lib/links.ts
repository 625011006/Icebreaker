/** What the page shows. All of it is in the address, so Back and reload work. */
export type View = {
  /** What the student wants to research. */
  q: string;
  school: string;
  department: string;
  /** The id of the open professor. */
  p: string;
  /** Keeps only professors who take students or have an opening. */
  only: "" | "taking" | "opening";
  /** Which professors the list shows: the results, the saved ones or those emailed. */
  list: "" | "saved" | "emailed";
  /** Whether the list shows the email formats in place of professors. */
  formats: boolean;
  /** The name of the format shown as an example, when no professor is open. */
  format: string;
  /** Whether a professor's own profile is open, to edit. */
  profile: boolean;
};

/**
 * The link to a view. It is all behind a "#", which browsers never send to the server,
 * so what students search for doesn't end up in anyone's logs.
 */
export function link({ q, school, department, p, only, list, formats, format, profile }: Partial<View>) {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (school) params.set("school", school);
  if (department) params.set("department", department);
  if (p) params.set("p", p);
  if (only) params.set("only", only);
  if (list) params.set("list", list);
  if (formats) params.set("show", "formats");
  if (formats && format) params.set("format", format);
  // One thing is open at a time, so links from the profile page lead away from it.
  if (profile && !p && !formats) params.set("show", "profile");
  return `#${params}`;
}

export function readLink(hash: string): View {
  const params = new URLSearchParams(hash.replace(/^#/, ""));
  const one = (name: string) => params.get(name)?.trim() ?? "";
  const only = one("only");
  const list = one("list");
  return {
    q: one("q"),
    school: one("school"),
    department: one("department"),
    p: one("p"),
    only: only === "taking" || only === "opening" ? only : "",
    list: list === "saved" || list === "emailed" ? list : "",
    formats: one("show") === "formats",
    format: one("format"),
    profile: one("show") === "profile",
  };
}
