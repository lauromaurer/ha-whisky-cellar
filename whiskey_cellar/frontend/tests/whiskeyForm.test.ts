import assert from "node:assert/strict";
import { test } from "node:test";
import type { WhiskeyFields } from "../src/lib/api.ts";
import { canFill, emptyForm, formFromWhiskey, mergeReading, parsePrice, toFields, withReading } from "../src/lib/whiskeyForm.ts";

const FIELDS: WhiskeyFields = {
  distillery: "Haus Kiku", bottler: "", name: "Reserve", type: "bourbon", country: "USA", region: "Kentucky",
  age_years: 9, abv: 50.5, casks: "Eiche", smokiness: 0, distilled_year: 2014, bottled_year: 2023, batch: "7",
  cask_strength: false, non_chill_filtered: true, natural_colour: null, notes: "Geschenk",
};

test("editing and saving without a change gives the same fields", () => {
  assert.deepEqual(toFields(formFromWhiskey(FIELDS)), FIELDS);
});

test("typed text: trimmed, decimal comma allowed, empty = unknown", () => {
  const fields = toFields({ ...emptyForm(), distillery: "  Haus ", abv: "46,3", age_years: "", bottled_year: " 2020 " });
  assert.equal(fields.distillery, "Haus");
  assert.equal(fields.abv, 46.3);
  assert.equal(fields.age_years, null);
  assert.equal(fields.bottled_year, 2020);
  assert.equal(fields.smokiness, null);
  assert.equal(fields.cask_strength, null);
});

test("a reading fills what it knows and keeps the rest", () => {
  const form = withReading({ ...emptyForm(), name: "Von Hand", notes: "Meins" }, { distillery: "Haus", abv: 46, smokiness: 0, cask_strength: false });
  assert.equal(form.distillery, "Haus");
  assert.equal(form.abv, "46");
  assert.equal(form.smokiness, 0);
  assert.equal(form.cask_strength, false);
  assert.equal(form.name, "Von Hand");
  assert.equal(form.notes, "Meins");
  assert.equal(form.type, "single_malt");
});

test("reading the photo again is offered only while something is missing", () => {
  assert.equal(canFill(FIELDS), true); // natural colour unknown
  assert.equal(canFill({ ...FIELDS, natural_colour: true }), false); // no bottler is normal
  assert.equal(canFill({ ...FIELDS, natural_colour: true, abv: null }), true);
});

test("a price: francs with point or comma, empty = unknown, anything else is refused", () => {
  assert.equal(parsePrice("79.90"), 79.9);
  assert.equal(parsePrice("79,9"), 79.9);
  assert.equal(parsePrice(" "), null);
  assert.equal(parsePrice("viel"), undefined);
  assert.equal(parsePrice("-5"), undefined);
});

test("a late reading fills only what nobody has typed yet", () => {
  const typed = { ...emptyForm(), name: "Von Hand", notes: "Meins", smokiness: 0, cask_strength: true };
  const form = mergeReading(typed, FIELDS);
  assert.equal(form.name, "Von Hand");
  assert.equal(form.notes, "Meins");
  assert.equal(form.smokiness, 0);
  assert.equal(form.cask_strength, true);
  assert.equal(form.distillery, "Haus Kiku");
  assert.equal(form.type, "bourbon");
  assert.equal(form.abv, "50.5");
  assert.equal(form.non_chill_filtered, true);
});

test("a late reading keeps the type picked by hand, and an empty one changes nothing", () => {
  assert.equal(mergeReading({ ...emptyForm(), type: "rye" }, FIELDS).type, "rye");
  const typed = { ...emptyForm(), distillery: "Haus" };
  assert.deepEqual(mergeReading(typed, {}), typed);
});
