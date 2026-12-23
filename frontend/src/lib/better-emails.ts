/** Two nudges: towards professors with fewer emails this week, and towards a personal line. */

/**
 * The first `size` rows to show, and the rest. Professors several students emailed this
 * week give up their place at the top, but stay in the list in their usual order.
 */
export function splitTop<T extends { id: string }>(rows: T[], busy: string[], size: number) {
  const isBusy = (row: T) => busy.includes(row.id);
  const top = [...rows.filter((r) => !isBusy(r)), ...rows.filter(isBusy)].slice(0, size);
  return {
    top,
    rest: rows.filter((row) => !top.includes(row)),
    /** How many would have been at the top. */
    moved: rows.slice(0, size).filter((row) => !top.includes(row)).length,
  };
}

const words = (text: string) => text.toLowerCase().match(/[\p{L}\p{N}'’-]+/gu) ?? [];

/** More than a name, year and major, which fill the blanks. */
const PERSONAL = 12;

/** Whether the student wrote about a sentence of their own, beyond filling in blanks. */
export function hasPersonalLine(original: string, text: string): boolean {
  const left = new Map<string, number>();
  for (const word of words(original)) left.set(word, (left.get(word) ?? 0) + 1);
  let added = 0;
  for (const word of words(text)) {
    const n = left.get(word) ?? 0;
    if (n > 0) left.set(word, n - 1);
    else added += 1;
  }
  return added >= PERSONAL;
}
