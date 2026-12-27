import assert from "node:assert/strict";
import { test } from "node:test";
import type { ListedBottle, ListedDram } from "../src/lib/api.ts";
import { ageOf, filterDrams, monthOf, peopleOf, sortOpen } from "../src/lib/tastings.ts";

function dram(over: Partial<ListedDram>): ListedDram {
  return {
    id: 1, bottle_id: 1, whiskey_id: 1, at: "2026-12-01 19:00:00", by_user: "Alex", amount_ml: 40, water_drops: null,
    drunk_abv: null, rating: null, nose: "", palate: "", finish: "", note: "",
    distillery: "Glen Test", bottler: "", name: "", type: "single_malt", country: "", region: "", age_years: 12, abv: 46,
    smokiness: null, open_months: null, look: null, label_url: null, back_label_url: null, ...over,
  };
}

test("tastings are filtered by stars, person and type together", () => {
  const drams = [
    dram({ id: 1, rating: 5 }),
    dram({ id: 2, rating: 3, by_user: "Kim" }),
    dram({ id: 3, type: "bourbon" }),
    dram({ id: 4, rating: 4, type: "bourbon", by_user: "Kim" }),
  ];
  const ids = (f: Parameters<typeof filterDrams>[1]) => filterDrams(drams, f).map((d) => d.id);
  assert.deepEqual(ids({ stars: null, person: null, type: null }), [1, 2, 3, 4]);
  assert.deepEqual(ids({ stars: 4, person: null, type: null }), [1, 4], "at least that many");
  assert.deepEqual(ids({ stars: "none", person: null, type: null }), [3]);
  assert.deepEqual(ids({ stars: 3, person: "Kim", type: "bourbon" }), [4]);
});

test("people are listed once, by name, without the unknown", () => {
  assert.deepEqual(peopleOf([dram({ by_user: "Kim" }), dram({}), dram({ by_user: "Kim" }), dram({ by_user: "" })]), ["Alex", "Kim"]);
});

function open(id: number, opened_at: string, open_months: number | null, level_ml = 700): ListedBottle {
  return { id, opened_at, open_months, level_ml, size_ml: 700, state: "open" } as ListedBottle;
}

test("open bottles: past its best first, then finish soon, then the longest open", () => {
  const today = new Date(2026, 11, 27);
  const bottles = [
    open(1, "2026-12-01 12:00:00", 24),
    open(2, "2024-01-01 12:00:00", null),
    open(3, "2026-01-10 12:00:00", 12),
    open(4, "2025-01-01 12:00:00", 12),
    open(5, "2024-06-01 12:00:00", 12),
  ];
  assert.deepEqual(sortOpen(bottles, today).map((b) => b.id), [5, 4, 3, 2, 1]);
  assert.deepEqual(bottles.map((b) => b.id), [1, 2, 3, 4, 5], "the list itself stays as it is");
});

test("how long a bottle has been open: days, then whole months, then years", () => {
  const today = new Date(2026, 11, 27, 20);
  const age = (at: string) => ageOf(at, today);
  assert.deepEqual(age("2026-12-27 08:00:00"), { unit: "today", count: 0 });
  assert.deepEqual(age("2026-12-26 08:00:00"), { unit: "days", count: 1 });
  assert.deepEqual(age("2026-11-28 12:00:00"), { unit: "days", count: 29 });
  assert.deepEqual(age("2026-11-27 12:00:00"), { unit: "months", count: 1 });
  assert.deepEqual(age("2025-01-28 12:00:00"), { unit: "months", count: 22 });
  assert.deepEqual(age("2024-12-27 12:00:00"), { unit: "years", count: 2 });
});

test("the journal's month headings use local time", () => {
  assert.equal(monthOf("2026-12-15 12:00:00"), "2026-12");
});
