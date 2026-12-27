import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

type Texts = Record<string, string>;
const load = (lang: string): Texts =>
  JSON.parse(readFileSync(new URL(`../src/locales/${lang}.json`, import.meta.url), "utf8"));
const de = load("de");
const en = load("en");
const all = [...Object.entries(de), ...Object.entries(en)];

test("German and English have the same keys", () => {
  assert.deepEqual(Object.keys(de).sort(), Object.keys(en).sort());
});

test("no text is empty, and both languages use the same parameters", () => {
  const params = (text: string) => [...new Set([...text.matchAll(/\{(\w+)/g)].map((m) => m[1]))].sort();
  for (const key of Object.keys(de)) {
    assert.ok(de[key].trim() && en[key].trim(), key);
    assert.deepEqual(params(de[key]), params(en[key]), key);
  }
});

test("Swiss spelling: ss, never ß", () => {
  for (const [key, text] of all) assert.ok(!text.includes("ß"), key);
});

test("no words of the sister apps, except a cigar to go with a whisky", () => {
  const words =
    /humidor|tabak|tobacco|bauchbinde|deckblatt|umblatt|wrapper|vitola|ringmass|ring gauge|geraucht|rauchbereit|smoked|kistendatum|box date|\bkisten?\b|\bbox(es)?\b|rebsorte|grape|jahrgang|trinkfenster|drinking window|karibik|caribbean/i;
  for (const [key, text] of all) {
    assert.ok(!words.test(text), `${key}: ${text}`);
    if (!/^(pairing|profile)\./.test(key)) assert.ok(!/zigarre|cigar/i.test(text), `${key}: ${text}`);
  }
});

test("the spelling is always whisky, without an e", () => {
  for (const [key, text] of all) assert.ok(!/whiskey/i.test(text), `${key}: ${text}`);
});

test("German texts say Whisky, Flasche, Schrank and Tablar, never the code words", () => {
  for (const [key, text] of Object.entries(de)) {
    const shown = text.replace(/\{[^}|]*/g, "");
    assert.ok(!/whiskies|\bbottles?\b|cabinet|\bshel(f|ves)\b|\bdrams?\b/i.test(shown), `${key}: ${text}`);
  }
});

test("every refusal code has a sentence", () => {
  const codes = [
    "whisky_not_found", "bottle_not_found", "dram_not_found", "no_photo",
    "keep_sealed", "level_above_size", "bottle_sealed", "bottle_not_sealed", "bottle_not_open", "bottle_not_full", "bottle_finished", "bottle_not_finished",
    "bottle_not_in_cellar", "cabinet_not_found", "cabinet_name_taken", "cabinet_not_empty",
    "shelf_in_use", "shelf_too_small", "shelf_unknown", "shelf_not_found", "shelf_full", "generic",
  ];
  for (const code of codes) assert.ok(de[`error.${code}`], code);
});
