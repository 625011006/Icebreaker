/** What the page shows. All of it is in the address, so Back and reload work. */
export type View = {
  /** What the student wants to research. */
  q: string;
  school: string;
  department: string;
  /** The id of the open professor. */
  p: string;
  /** Which professors the list shows: the results, the saved ones or those emailed. */
  list: "" | "saved" | "emailed";
  /** Whether the list shows the email formats in place of professors. */
  formats: boolean;
  /** The name of the format shown as an example, when no professor is open. */
  format: string;
};

/**
 * The link to a view. It is all behind a "#", which browsers never send to the server,
 * so what students search for doesn't end up in anyone's logs.
 */
export function link({ q, school, department, p, list, formats, format }: Partial<View>) {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (school) params.set("school", school);
  if (department) params.set("department", department);
  if (p) params.set("p", p);
  if (list) params.set("list", list);
  if (formats) params.set("show", "formats");
  if (formats && format) params.set("format", format);
  return `#${params}`;
}

export function readLink(hash: string): View {
  const params = new URLSearchParams(hash.replace(/^#/, ""));
  const one = (name: string) => params.get(name)?.trim() ?? "";
  const list = one("list");
  return {
    q: one("q"),
    school: one("school"),
    department: one("department"),
    p: one("p"),
    list: list === "saved" || list === "emailed" ? list : "",
    formats: one("show") === "formats",
    format: one("format"),
  };
}
