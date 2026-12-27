// Run with `npm test` (Node's own test runner; Node strips the types itself).
import assert from "node:assert/strict";
import { test } from "node:test";
import { finishSoon, goodUntil, openState } from "../src/lib/openAdvice.ts";

/** Opened at noon UTC, so the local day is the same everywhere in Europe. */
const bottle = (level_ml: number, opened = "2026-01-15") => ({ size_ml: 700, level_ml, opened_at: `${opened} 12:00:00` });
/** A local day; month 1 = January. */
const day = (y: number, m: number, d: number) => new Date(y, m - 1, d, 15, 30);
const text = (date: Date | null) => date && [date.getFullYear(), date.getMonth() + 1, date.getDate()].join("-");

test("at least half full: the full advice", () => {
  assert.equal(text(goodUntil(12, bottle(700))), "2027-1-15");
  assert.equal(text(goodUntil(12, bottle(350))), "2027-1-15");
});

test("less than half full: half the time; less than a quarter: a quarter", () => {
  assert.equal(text(goodUntil(12, bottle(349))), "2026-7-15");
  assert.equal(text(goodUntil(12, bottle(175))), "2026-7-15");
  assert.equal(text(goodUntil(12, bottle(174))), "2026-4-15");
  assert.equal(text(goodUntil(12, bottle(0))), "2026-4-15");
});

test("a part of a month counts as days", () => {
  assert.equal(text(goodUntil(6, bottle(100))), "2026-3-2"); // 1.5 months: 15 Feb + 15 days
});

test("a shorter month ends on its last day", () => {
  assert.equal(text(goodUntil(1, bottle(700, "2026-01-31"))), "2026-2-28");
});

test("good, soon in the last month, past after the last day", () => {
  const b = bottle(700); // until 2027-01-15
  assert.equal(openState(12, b, day(2026, 12, 14)), "good");
  assert.equal(openState(12, b, day(2026, 12, 15)), "soon");
  assert.equal(openState(12, b, day(2027, 1, 15)), "soon");
  assert.equal(openState(12, b, day(2027, 1, 16)), "past");
});

test("no advice or not opened: no state", () => {
  assert.equal(openState(null, bottle(700), day(2026, 2, 1)), null);
  assert.equal(goodUntil(12, { ...bottle(700), opened_at: null }), null);
  assert.equal(openState(12, { ...bottle(700), opened_at: null }, day(2026, 2, 1)), null);
});

test("finish soon: an open bottle in its last month or past it", () => {
  const whiskey = (open_months: number | null, open_bottle: ReturnType<typeof bottle> | null) => ({ open_months, open_bottle });
  assert.equal(finishSoon(whiskey(12, bottle(700)), day(2026, 2, 1)), false);
  assert.equal(finishSoon(whiskey(12, bottle(700)), day(2027, 1, 1)), true);
  assert.equal(finishSoon(whiskey(12, bottle(700)), day(2028, 1, 1)), true);
  assert.equal(finishSoon(whiskey(12, null), day(2028, 1, 1)), false);
  assert.equal(finishSoon(whiskey(null, bottle(50)), day(2028, 1, 1)), false);
});
