import assert from "node:assert/strict";
import { test } from "node:test";
import { draftKey, parseDraft, parseFormats, parseSaved, splitDraftKey } from "./browser-storage.ts";
import { link, readLink } from "./links.ts";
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
  const view = { q: "ice & snow #1", school: "A", department: "", p: "ada", only: "taking" as const, saved: true, formats: true, format: "very short", profile: false };
  assert.match(link(view), /^#/);
  assert.deepEqual(readLink(link(view)), view);
  assert.equal(readLink(link({ profile: true })).profile, true);
  assert.equal(readLink(link({ profile: true, p: "ada" })).profile, false);
  assert.equal(link({}), "#");
  assert.equal(readLink("").q, "");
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
