import assert from "node:assert/strict";
import { test } from "node:test";
import { climateState, formatTemperature, matches, moved, refuses, slotsShown } from "../src/lib/cabinet.ts";

test("search finds distillery, bottler and name, ignoring case and accents", () => {
  const bottle = { distillery: "Càrn Mòr", bottler: "Alex & Kim", name: "Port Cask" };
  assert.ok(matches(bottle, ""));
  assert.ok(matches(bottle, " carn mor "));
  assert.ok(matches(bottle, "kim"));
  assert.ok(matches(bottle, "port carn"), "words in any order");
  assert.ok(!matches(bottle, "sherry"));
});

test("a shelf shows its free places, but only as many rows as it needs", () => {
  assert.equal(slotsShown(3, 8, 14), 8, "a small shelf shows every place");
  assert.equal(slotsShown(0, 200, 14), 14, "an empty large one shows one row");
  assert.equal(slotsShown(15, 200, 14), 28, "the second row is filled up");
  assert.equal(slotsShown(28, 30, 14), 28);
  assert.equal(slotsShown(29, 30, 14), 30, "never more than there is room for");
});

test("a full shelf refuses a bottle, except one that already stands there", () => {
  const shelf = { capacity: 2, bottles: [{ id: 1 }, { id: 2 }] };
  assert.equal(refuses(shelf, 3), true);
  assert.equal(refuses(shelf, 2), false);
  assert.equal(refuses({ ...shelf, capacity: 3 }, 3), false);
});

test("temperature is judged against the target range, its limits included", () => {
  assert.equal(climateState({ value: 12, status: "ok", unit: "°C" }, 12, 22), "ok");
  assert.equal(climateState({ value: 22, status: "ok", unit: "°C" }, 12, 22), "ok");
  assert.equal(climateState({ value: 11.9, status: "ok", unit: "°C" }, 12, 22), "cold");
  assert.equal(climateState({ value: 22.1, status: "ok", unit: "°C" }, 12, 22), "warm");
});

test("a Fahrenheit sensor is compared with the target in °C", () => {
  assert.equal(climateState({ value: 68, status: "ok", unit: "°F" }, 12, 22), "ok");
  assert.equal(climateState({ value: 80, status: "ok", unit: "°F" }, 12, 22), "warm");
});

test("no sensor: nothing to judge; a silent one is unavailable", () => {
  assert.equal(climateState(null, 12, 22), null);
  assert.equal(climateState(undefined, 12, 22), null);
  assert.equal(climateState({ value: null, status: "unavailable", unit: "" }, 12, 22), "unavailable");
});

test("the target range as text", () => {
  assert.equal(formatTemperature(12, 22), "12–22 °C");
  assert.equal(formatTemperature(18, 18), "18 °C");
});

test("moving one item up or down gives the new order of ids", () => {
  const items = [{ id: 5 }, { id: 6 }, { id: 7 }];
  assert.deepEqual(moved(items, 1, -1), [6, 5, 7]);
  assert.deepEqual(moved(items, 1, 1), [5, 7, 6]);
});
