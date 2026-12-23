import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { hasPersonalLine, splitTop } from "./better-emails.ts";
import { draftKey, parseDraft, parseFormats, parseSaved, splitDraftKey } from "./browser-storage.ts";
import { link, readLink } from "./links.ts";
import { MAJORS, departmentsFor } from "./majors.ts";
import { type Outreach, inOrder, isDue, parseOutreach, shortDay, today, daysAfter } from "./outreach-steps.ts";
import { NEW_PROFILE, fillBlanks, fromHex, resumeProblem, toHex } from "./student-profile.ts";
import { settingsProblem } from "./supabase/keys.ts";

const URL_OK = "https://abcdefgh.supabase.co";
const token = (role: string) => `x.${btoa(JSON.stringify({ role }))}.x`;

test("the site starts with both settings, or with neither", () => {
  assert.equal(settingsProblem("", ""), "");
  assert.equal(settingsProblem(URL_OK, "sb_publishable_abc"), "");
  assert.equal(settingsProblem(URL_OK, token("anon")), "");
  assert.equal(settingsProblem("http://127.0.0.1:54321", "sb_publishable_abc"), "");
  assert.match(settingsProblem(URL_OK, ""), /KEY is empty/);
  assert.match(settingsProblem("", "sb_publishable_abc"), /URL is empty/);
});

test("the secret key is refused, in the old and the new form", () => {
  assert.match(settingsProblem(URL_OK, "sb_secret_abc"), /SECRET/);
  assert.match(settingsProblem("", "sb_secret_abc"), /SECRET/);
  assert.match(settingsProblem(URL_OK, token("service_role")), /SECRET/);
});

test("a wrong key or a dashboard address is refused", () => {
  assert.match(settingsProblem(URL_OK, "my-password"), /key looks wrong/);
  assert.match(
    settingsProblem("https://supabase.com/dashboard/project/abc", "sb_publishable_abc"),
    /address looks wrong/,
  );
});

test("a link keeps everything behind the #, where servers can't see it", () => {
  const view = { q: "ice & snow #1", school: "A", department: "", p: "ada", only: "taking" as const, list: "emailed" as const, formats: true, format: "very short", profile: false, me: false, matches: false };
  assert.match(link(view), /^#/);
  assert.deepEqual(readLink(link(view)), view);
  assert.equal(readLink(link({ profile: true })).profile, true);
  assert.equal(readLink(link({ profile: true, p: "ada" })).profile, false);
  for (const page of ["me", "matches"] as const) {
    assert.equal(readLink(link({ [page]: true }))[page], true);
    assert.equal(readLink(link({ [page]: true, p: "ada" }))[page], false);
  }
  assert.equal(link({}), "#");
  assert.equal(readLink("").q, "");
  assert.equal(readLink("#list=other").list, "");
});

test("a topic with a | in it survives the draft's key", () => {
  assert.deepEqual(splitDraftKey(draftKey("ada-lovelace", "a|b")), {
    professor_id: "ada-lovelace",
    q: "a|b",
  });
});

test("broken browser storage is ignored", () => {
  assert.deepEqual(parseSaved("{oops"), []);
  assert.deepEqual(parseSaved('[1, null, {"id":"a","name":"A"}]'), [{ id: "a", name: "A" }]);
  assert.deepEqual(parseFormats("{oops"), []);
  assert.deepEqual(parseFormats('[1, null, "classic"]'), ["classic"]);
  assert.equal(parseDraft('{"subject":"Hi"}'), null);
  assert.deepEqual(parseDraft('{"subject":"Hi","body":"B","original":{"subject":1}}'), {
    subject: "Hi",
    body: "B",
  });
});

const sent: Outreach = {
  id: "ada",
  name: "Ada",
  department: "",
  q: "",
  status: "sent",
  sent_on: "2026-12-28",
  remind_on: "2027-01-04",
};

test("a follow-up is due a week later, unless they replied or it was turned off", () => {
  assert.equal(daysAfter(sent.sent_on), sent.remind_on);
  assert.equal(daysAfter(sent.sent_on, 14), "2027-01-11");
  assert.equal(isDue(sent, "2027-01-03"), false);
  assert.equal(isDue(sent, "2027-01-04"), true);
  assert.equal(isDue({ ...sent, status: "replied" }, "2027-01-04"), false);
  assert.equal(isDue({ ...sent, remind_on: null }, "2027-01-04"), false);
});

test("days are the student's own, and those to follow up on come first", () => {
  assert.equal(today(new Date(2026, 11, 5, 23, 59)), "2026-12-05");
  assert.equal(shortDay("2026-12-05", "2026-12-23"), "Dec 5");
  assert.equal(shortDay("2026-12-05", "2027-01-02"), "Dec 5, 2026");
  const newer: Outreach = { ...sent, id: "bo", sent_on: "2027-01-03", remind_on: "2027-01-10" };
  const oldest: Outreach = { ...sent, id: "cy", status: "replied", sent_on: "2026-12-01" };
  assert.deepEqual(
    inOrder([oldest, newer, sent], "2027-01-04").map((o) => o.id),
    ["ada", "bo", "cy"],
  );
});

test("broken outreach in the browser is ignored", () => {
  assert.deepEqual(parseOutreach("{oops"), []);
  assert.deepEqual(parseOutreach(JSON.stringify([null, sent, { ...sent, status: "x" }, { ...sent, sent_on: 5 }])), [sent]);
});

test("busy professors give up the top, but stay in the list", () => {
  const rows = ["a", "b", "c", "d"].map((id) => ({ id }));
  const ids = (list: { id: string }[]) => list.map((row) => row.id).join("");
  const split = (busy: string[], size: number) => {
    const { top, rest, moved } = splitTop(rows, busy, size);
    return [ids(top), ids(rest), moved];
  };
  assert.deepEqual(split([], 2), ["ab", "cd", 0]);
  assert.deepEqual(split(["a"], 2), ["bc", "ad", 1]);
  assert.deepEqual(split(["d"], 2), ["ab", "cd", 0]);
  assert.deepEqual(split(["a", "b", "c"], 2), ["da", "bc", 1]);
});

test("filling in the blanks isn't a personal line, but a sentence is", () => {
  const original = "I'm [your name], a [year] [major] major. Thanks, [your name]";
  const filled = "I'm Ana Maria Lopez, a third-year Biological Sciences major. Thanks, Ana Maria Lopez";
  assert.equal(hasPersonalLine(original, original), false);
  assert.equal(hasPersonalLine(original, filled), false);
  assert.equal(
    hasPersonalLine(original, `${filled} I got curious about glaciers after a field trip to Alaska.`),
    true,
  );
});

test("a draft takes the student's name, year and major", () => {
  const ana = { ...NEW_PROFILE, name: "Ana Lopez", major: "Economics", year: "third" as const };
  const fill = (text: string, more = {}) => fillBlanks(text, { ...ana, ...more });
  assert.equal(
    fill("I'm [your name], a [year] [major] major with [skills]."),
    "I'm Ana Lopez, a third-year Economics major with [skills].",
  );
  assert.equal(fill("I'm in my [year] year as a [major] major."), "I'm in my third year as an Economics major.");
  assert.equal(fill("as a [major] major", { major: "Chemistry" }), "as a Chemistry major");
  assert.equal(fill("Thanks,\n[year], [major]\n[year] year"), "Thanks,\nThird-year, Economics\nThird year");
  assert.equal(fill("[your name]", { name: "$& Co" }), "$& Co");
});

test("what a student hasn't said stays a blank", () => {
  const text = "I'm [your name], a [year] [major] major.";
  assert.equal(fillBlanks(text, null), text);
  assert.equal(fillBlanks(text, NEW_PROFILE), text);
  assert.equal(fillBlanks(text, { ...NEW_PROFILE, name: "Ana", fill_drafts: false }), text);
  assert.equal(
    fillBlanks(text, { ...NEW_PROFILE, major: "Undeclared", year: "first" }),
    "I'm [your name], a first-year [major] major.",
  );
});

test("every major leads to departments that exist", () => {
  const roster = readFileSync(new URL("../../../data/professors.csv", import.meta.url), "utf8");
  for (const [major, departments] of Object.entries(MAJORS)) {
    assert.ok(departments.length > 0, major);
    for (const department of departments)
      assert.ok(
        roster.includes(`,${department.includes(",") ? `"${department}"` : department},`),
        `${major}: ${department}`,
      );
  }
  assert.deepEqual(departmentsFor("Undeclared"), []);
  assert.deepEqual(departmentsFor("constructor"), []);
});

test("a resume is a small PDF, and comes back the way it went in", () => {
  const pdf = new TextEncoder().encode("%PDF-1.7 \u00ff");
  assert.equal(resumeProblem(pdf, pdf.length), "");
  assert.match(resumeProblem(pdf, 3_000_000), /2 MB/);
  assert.match(resumeProblem(new TextEncoder().encode("PK"), 2), /isn’t a PDF/);
  assert.deepEqual(fromHex(toHex(pdf)), pdf);
});
