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
};

export function link({ q, school, department, p, saved }: Partial<View>) {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (school) params.set("school", school);
  if (department) params.set("department", department);
  if (p) params.set("p", p);
  if (saved) params.set("list", "saved");
  const query = params.toString();
  return query ? `/?${query}` : "/";
}

/** Where to go after signing in. Anything that isn't a page here becomes the home page. */
export function pageOnThisSite(next: string | null, origin: string): URL {
  const home = new URL("/", origin);
  try {
    const url = new URL(next ?? "/", origin);
    return url.origin === home.origin ? url : home;
  } catch {
    return home;
  }
}
