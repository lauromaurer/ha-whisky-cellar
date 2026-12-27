import assert from "node:assert/strict";
import { test } from "node:test";
import { format, formatMonthYear } from "../src/lib/format.ts";

test("fills placeholders", () => {
  assert.equal(format("{a} · {b}", { a: 1, b: "x" }), "1 · x");
});

test("a missing parameter stays visible", () => {
  assert.equal(format("{a} {b}", { a: 1 }), "1 {b}");
});

test("picks singular for 1, plural otherwise", () => {
  const text = "{whiskeys} {whiskeys|Sorte|Sorten} · {bottles} {bottles|Flasche|Flaschen}";
  assert.equal(format(text, { whiskeys: 1, bottles: 1 }), "1 Sorte · 1 Flasche");
  assert.equal(format(text, { whiskeys: 2, bottles: 0 }), "2 Sorten · 0 Flaschen");
});

test("an empty form is allowed", () => {
  assert.equal(format("{n} field{n||s}", { n: 1 }), "1 field");
  assert.equal(format("{n} field{n||s}", { n: 3 }), "3 fields");
});

test("a date as month and year", () => {
  assert.equal(formatMonthYear(new Date(2027, 10, 30)), "11.2027");
  assert.equal(formatMonthYear(new Date(2027, 2, 1)), "03.2027");
});
