import assert from "node:assert/strict";
import { test } from "node:test";
import type { Whisky } from "../src/lib/api.ts";
import { inState, matchesPlace, matchesSmoke, placesOf, sortWhiskies } from "../src/lib/listFilter.ts";

test("place: everywhere, a whole country, or one region", () => {
  const b = { country: "Schottland", region: "Islay" };
  assert.equal(matchesPlace(b, ""), true);
  assert.equal(matchesPlace(b, "Schottland"), true);
  assert.equal(matchesPlace(b, "Schottland\tIslay"), true);
  assert.equal(matchesPlace(b, "Schottland\tSpeyside"), false);
  assert.equal(matchesPlace(b, "Japan"), false);
});

test("placesOf lists countries with their regions, sorted, without empty countries", () => {
  const items = [
    { country: "Schottland", region: "Speyside" },
    { country: "Japan", region: "" },
    { country: "Schottland", region: "Islay" },
    { country: "", region: "Irgendwo" },
  ];
  assert.deepEqual(placesOf(items), [
    { country: "Japan", regions: [] },
    { country: "Schottland", regions: ["Islay", "Speyside"] },
  ]);
});

test("placesOf keeps the chosen place even when no item has it any more", () => {
  assert.deepEqual(placesOf([], "USA\tKentucky"), [{ country: "USA", regions: ["Kentucky"] }]);
});

test("smokiness: none, light, strong; unknown only without a filter", () => {
  const fits = (smokiness: number | null) => (["none", "light", "strong"] as const).filter((f) => matchesSmoke({ smokiness }, f));
  assert.deepEqual(fits(0), ["none"]);
  assert.deepEqual(fits(1), ["light"]);
  assert.deepEqual(fits(2), ["light"]);
  assert.deepEqual(fits(3), ["strong"]);
  assert.deepEqual(fits(5), ["strong"]);
  assert.deepEqual(fits(null), []);
  assert.equal(matchesSmoke({ smokiness: null }, null), true);
});

test("open and sealed: a whisky with both is in both", () => {
  const today = new Date(2026, 5, 1);
  const whisky = (bottle_count: number, open_count: number) => ({ bottle_count, open_count, open_months: null, open_bottle: null });
  assert.equal(inState(whisky(2, 1), "open", today), true);
  assert.equal(inState(whisky(2, 1), "sealed", today), true);
  assert.equal(inState(whisky(1, 1), "sealed", today), false);
  assert.equal(inState(whisky(1, 0), "open", today), false);
  assert.equal(inState(whisky(1, 0), null, today), true);
});

test("finish soon goes by the open bottle", () => {
  const today = new Date(2026, 5, 1);
  const whisky = (opened_at: string) => ({
    bottle_count: 1, open_count: 1, open_months: 12, open_bottle: { id: 1, size_ml: 700, level_ml: 600, opened_at },
  });
  assert.equal(inState(whisky("2025-06-10 12:00:00"), "soon", today), true);
  assert.equal(inState(whisky("2026-05-10 12:00:00"), "soon", today), false);
});

test("whiskies: types in display order, numbers by value, empty last both ways", () => {
  const whisky = (id: number, over: Partial<Whisky>) => ({ id, name: "", ...over }) as Whisky;
  const list = [
    whisky(1, { type: "rye", abv: 50, name: "" }),
    whisky(2, { type: "single_malt", abv: 43, name: "Zehn" }),
    whisky(3, { type: "bourbon", abv: null, name: "Acht" }),
  ];
  const ids = (...args: [Parameters<typeof sortWhiskies>[1], boolean]) => sortWhiskies(list, ...args).map((w) => w.id);
  assert.deepEqual(ids("type", true), [2, 3, 1]);
  assert.deepEqual(ids("abv", true), [2, 1, 3]);
  assert.deepEqual(ids("abv", false), [1, 2, 3]);
  assert.deepEqual(ids("name", true), [3, 2, 1]);
  assert.deepEqual(ids("name", false), [2, 3, 1]);
});

test("whiskies by open bottle: the one to finish first comes first", () => {
  const whisky = (id: number, opened_at: string | null) =>
    ({ id, open_months: 12, open_bottle: opened_at && { id, size_ml: 700, level_ml: 600, opened_at } }) as unknown as Whisky;
  const list = [whisky(1, null), whisky(2, "2026-05-01 12:00:00"), whisky(3, "2026-01-01 12:00:00")];
  assert.deepEqual(sortWhiskies(list, "open", true).map((w) => w.id), [3, 2, 1]);
});
