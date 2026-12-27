import assert from "node:assert/strict";
import { test } from "node:test";
import { formatAbv, formatAge, formatMl, fullWhiskeyTitle, originOf, parseUtc, whiskeyTitle } from "../src/lib/whiskey.ts";

test("title: name and age, without what is empty", () => {
  assert.equal(whiskeyTitle({ name: "Offerman Edition", age_years: 11 }), "Offerman Edition 11");
  assert.equal(whiskeyTitle({ name: "", age_years: 16 }), "16");
  assert.equal(whiskeyTitle({ name: "Uigeadail", age_years: null }), "Uigeadail");
  assert.equal(whiskeyTitle({}), "");
});

test("title: an age already in the name is not repeated", () => {
  assert.equal(whiskeyTitle({ name: "The Original 10 Years", age_years: 10 }), "The Original 10 Years");
  assert.equal(whiskeyTitle({ name: "10yo", age_years: 10 }), "10yo");
  assert.equal(whiskeyTitle({ name: "Batch 100", age_years: 10 }), "Batch 100 10");
});

test("full title starts with the distillery", () => {
  assert.equal(fullWhiskeyTitle({ distillery: "Lagavulin", name: "", age_years: 16 }), "Lagavulin 16");
  assert.equal(fullWhiskeyTitle({}), "");
});

test("alcohol", () => {
  assert.equal(formatAbv(46), "46 %");
  assert.equal(formatAbv(54.25), "54.3 %");
  assert.equal(formatAbv(null), "");
});

test("amounts in cl, large ones in litres, tiny ones in ml", () => {
  assert.equal(formatMl(40), "4 cl");
  assert.equal(formatMl(25), "2.5 cl");
  assert.equal(formatMl(700), "70 cl");
  assert.equal(formatMl(683), "68.3 cl");
  assert.equal(formatMl(1000), "1 l");
  assert.equal(formatMl(1750), "1.75 l");
  assert.equal(formatMl(5), "5 ml");
  assert.equal(formatMl(0), "0 cl");
});

test("age in both languages", () => {
  assert.equal(formatAge(12, "de"), "12 Jahre");
  assert.equal(formatAge(1, "de"), "1 Jahr");
  assert.equal(formatAge(12, "en"), "12 years");
  assert.equal(formatAge(null, "de"), "");
});

test("origin: region and country", () => {
  assert.equal(originOf({ region: "Islay", country: "Schottland" }), "Islay, Schottland");
  assert.equal(originOf({ region: "", country: "USA" }), "USA");
});

test("stored times are UTC", () => {
  assert.equal(parseUtc("2026-05-01 18:00:00").toISOString(), "2026-05-01T18:00:00.000Z");
});
