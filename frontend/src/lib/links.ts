/** What the page shows. All of it is in the address, so Back and reload work. */
export type View = {
  /** What the student wants to research. */
  q: string;
  school: string;
  department: string;
  /** The id of the open professor. */
  p: string;
  /** Whether the list shows the saved professors. */
  saved: boolean;
  /** Whether the email formats are shown, in place of the open professor. */
  formats: boolean;
};

/**
 * The link to a view. It is all behind a "#", which browsers never send to the server,
 * so what students search for doesn't end up in anyone's logs.
 */
export function link({ q, school, department, p, saved, formats }: Partial<View>) {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (school) params.set("school", school);
  if (department) params.set("department", department);
  if (p) params.set("p", p);
  if (saved) params.set("list", "saved");
  if (formats) params.set("show", "formats");
  return `#${params}`;
}

export function readLink(hash: string): View {
  const params = new URLSearchParams(hash.replace(/^#/, ""));
  const one = (name: string) => params.get(name)?.trim() ?? "";
  return {
    q: one("q"),
    school: one("school"),
    department: one("department"),
    p: one("p"),
    saved: one("list") === "saved",
    formats: one("show") === "formats",
  };
}
