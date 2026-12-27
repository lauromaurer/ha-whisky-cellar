import assert from "node:assert/strict";
import { test } from "node:test";
import { calibrate } from "../src/lib/drops.ts";

test("counting the drops that make 5 ml gives the drops per ml", () => {
  assert.equal(calibrate(100), 20);
  assert.equal(calibrate(87), 17.4);
});

test("a count outside of what a dropper can do gives nothing", () => {
  for (const drops of [0, -5, 10, 400, Number.NaN, null]) assert.equal(calibrate(drops), null, String(drops));
  assert.equal(calibrate(25), 5);
  assert.equal(calibrate(300), 60);
});
