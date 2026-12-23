/** What a student says about themselves, and what drafts take from it. */

export const YEARS = {
  first: "First year",
  second: "Second year",
  third: "Third year",
  fourth: "Fourth year",
  fifth: "Fifth year or later",
} as const;
export type Year = keyof typeof YEARS;

/** UCI only for now. Another school needs its own professors and majors. */
export const SCHOOLS = { UCI: "UC Irvine" };

export type StudentProfile = {
  name: string;
  school: string;
  major: string;
  year: "" | Year;
  interests: string;
  about: string;
  fill_drafts: boolean;
  /** Days until a follow-up is suggested. 0 for never. */
  follow_up_days: number;
};

export const NEW_PROFILE: StudentProfile = {
  name: "",
  school: "UCI",
  major: "",
  year: "",
  interests: "",
  about: "",
  fill_drafts: true,
  follow_up_days: 7,
};

/** The longest each text may be, the same as in supabase/migrations. */
export const LONGEST = { name: 100, interests: 300, about: 1000 };

type Known = Pick<StudentProfile, "name" | "major" | "year" | "fill_drafts">;

/**
 * Puts the student's name, year and major in the blanks of an email. What they haven't
 * said stays a blank. An undeclared student has no major to name, so that stays one too.
 */
export function fillBlanks(text: string, profile: Known | null): string {
  if (!profile?.fill_drafts) return text;
  const { name, year } = profile;
  const major = profile.major === "Undeclared" ? "" : profile.major;
  let filled = text;
  if (name) filled = filled.replaceAll("[your name]", () => name);
  if (major)
    filled = filled.replace(/(\ba )?\[major\]/g, (_, a = "") =>
      `${a && /^[AEIO]/.test(major) ? "an " : a}${major}`,
    );
  if (year)
    // "in my third year", but "a third-year student". A line that starts with it is a list.
    filled = filled
      .replaceAll("[year] year", () => `${year} year`)
      .replaceAll("[year]", () => `${year}-year`)
      .replace(new RegExp(`^${year}[- ]year`, "gm"), (start) =>
        start.replace(/^./, (letter) => letter.toUpperCase()),
      );
  return filled;
}

/** What is wrong with a file as a resume, or "". The database checks the same. */
export const LARGEST_RESUME = 2 * 1024 * 1024;
export function resumeProblem(start: Uint8Array, size: number): string {
  if (String.fromCharCode(...start.slice(0, 5)) !== "%PDF-")
    return "That isn’t a PDF. In Word or Google Docs, save or download it as a PDF first.";
  if (size > LARGEST_RESUME) return "That file is over 2 MB. Export a smaller PDF and try again.";
  return "";
}

/** Bytes the way PostgreSQL writes them: "\x255044". */
export const toHex = (bytes: Uint8Array) =>
  `\\x${Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("")}`;

export function fromHex(text: string): Uint8Array<ArrayBuffer> {
  const bytes = new Uint8Array((text.length - 2) / 2);
  for (let i = 0; i < bytes.length; i++)
    bytes[i] = parseInt(text.slice(2 + i * 2, 4 + i * 2), 16);
  return bytes;
}
