import assert from "node:assert/strict";
import { test } from "node:test";
import type { MonthRow, StockRow } from "../src/lib/api.ts";
import { bySmokiness, byType, cellarValue, groupBy, lastYear, lastMonths, overTime, totals } from "../src/lib/stats.ts";

function row(over: Partial<StockRow>): StockRow {
  return {
    whiskey_id: 1, distillery: "Glen Test", bottler: "", name: "", type: "single_malt", country: "Schottland", region: "Islay",
    smokiness: 3, count: 1, open_count: 0, level_ml: 700, value: null, estimated: 0, unknown: 0, ...over,
  };
}

function month(m: string, added: number, finished = 0, poured_ml = 0): MonthRow {
  return { month: m, type: "single_malt", country: "Schottland", added, finished, poured_ml };
}

test("groupBy counts whiskeys and bottles and sorts the largest first", () => {
  const rows = [
    row({ whiskey_id: 1, country: "Irland", count: 1 }),
    row({ whiskey_id: 2, country: "Schottland", count: 3 }),
    row({ whiskey_id: 3, country: "Irland", count: 1 }),
  ];
  assert.deepEqual(groupBy(rows, (r) => r.country), [
    { key: "Schottland", bottles: 3, whiskeys: 1 },
    { key: "Irland", bottles: 2, whiskeys: 2 },
  ]);
});

test("byType has every type, empty ones as 0", () => {
  const t = byType([row({ type: "bourbon", count: 4 })]);
  assert.equal(t.bourbon, 4);
  assert.equal(t.rye, 0);
  assert.equal(Object.keys(t).length, 6);
});

test("bySmokiness shows 0 to 5 always, unknown last and only if there is any", () => {
  const bars = bySmokiness([row({ smokiness: 0 }), row({ smokiness: 4, type: "blend", count: 2 }), row({ smokiness: null })]);
  assert.deepEqual(bars.map((b) => [b.smokiness, b.bottles]), [[0, 1], [1, 0], [2, 0], [3, 0], [4, 2], [5, 0], [null, 1]]);
  assert.equal(bars[4].byType.blend, 2);
  assert.equal(bySmokiness([row({ smokiness: 5 })]).length, 6);
});

test("totals count bottles, open ones, what is left, and different whiskeys, countries and regions", () => {
  const rows = [
    row({ whiskey_id: 1, count: 3, open_count: 1, level_ml: 1700 }),
    row({ whiskey_id: 2, country: "Japan", region: "" }),
    row({ whiskey_id: 3, country: "", region: "", open_count: 1, level_ml: 100 }),
    row({ whiskey_id: 4, country: "Irland", region: "Cork", count: 0, level_ml: 0 }),
  ];
  assert.deepEqual(totals(rows), { bottles: 5, open: 2, level_ml: 2500, whiskeys: 3, countries: 2, regions: 1 });
});

test("overTime runs the total up to this month, filling quiet months", () => {
  const points = overTime([month("2026-01", 5), month("2026-03", 2, 3)], new Date(2026, 3, 15));
  assert.deepEqual(points.map((p) => [p.month, p.total]), [["2026-01", 5], ["2026-02", 5], ["2026-03", 4], ["2026-04", 4]]);
});

test("overTime crosses the year and sums all types and countries of a month", () => {
  const rows = [month("2025-12", 1, 0, 40), { ...month("2025-12", 2, 0, 20), type: "rye" as const }, month("2026-01", 0, 1)];
  const points = overTime(rows, new Date(2026, 0, 2));
  assert.deepEqual(points.map((p) => [p.month, p.total, p.added, p.poured_ml]), [["2025-12", 3, 3, 60], ["2026-01", 2, 0, 0]]);
});

test("lastYear sums what was finished and poured in the last 12 months only", () => {
  const rows = [month("2025-01", 10, 4, 500), month("2025-06", 0, 1, 40), month("2026-05", 0, 2, 60)];
  assert.deepEqual(lastYear(overTime(rows, new Date(2026, 4, 1))), { finished: 3, poured_ml: 100 });
});

test("lastMonths always gives that many months, also for a young cellar", () => {
  const months = lastMonths(overTime([month("2026-02", 1, 0, 40)], new Date(2026, 1, 3)), 3, new Date(2026, 1, 3));
  assert.deepEqual(months.map((m) => [m.month, m.poured_ml]), [["2025-12", 0], ["2026-01", 0], ["2026-02", 40]]);
  assert.equal(lastMonths([], 12, new Date(2026, 1, 3)).length, 12);
});

test("no data, no points", () => {
  assert.deepEqual(overTime([], new Date()), []);
});

test("cellar value: the sum of what is known, with how many are paid, estimated and unknown", () => {
  const value = cellarValue([
    row({ whiskey_id: 1, count: 2, value: 120 }),
    row({ whiskey_id: 2, count: 3, value: 200, estimated: 1, unknown: 1 }),
    row({ whiskey_id: 3, count: 1, unknown: 1 }),
  ]);
  assert.deepEqual(value, { total: 320, paid: 3, estimated: 1, unknown: 2 });
});
