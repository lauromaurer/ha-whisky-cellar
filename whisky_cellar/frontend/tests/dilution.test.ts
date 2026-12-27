import assert from "node:assert/strict";
import { test } from "node:test";
import { dilutedAbv, dropsFor } from "../src/lib/dilution.ts";

test("water lowers the alcohol", () => {
  assert.equal(dilutedAbv(20, 60, 100, 20), 48); // 20 ml + 5 ml water
  assert.equal(dilutedAbv(20, 46, 8, 20), 45.1); // one decimal
});

test("without water or without whisky the alcohol stays", () => {
  assert.equal(dilutedAbv(20, 46.3, 0, 20), 46.3);
  assert.equal(dilutedAbv(0, 46, 10, 20), 46);
});

test("drops for a target, in whole drops", () => {
  assert.equal(dropsFor(20, 60, 48, 20), 100);
  assert.equal(dropsFor(40, 46, 43, 20), 56); // 2.79 ml
  assert.equal(dropsFor(20, 60, 48, 25), 125); // smaller drops, more of them
});

test("a target that needs no water, or makes no sense, gives 0", () => {
  assert.equal(dropsFor(20, 46, 46, 20), 0);
  assert.equal(dropsFor(20, 46, 50, 20), 0);
  assert.equal(dropsFor(20, 46, 0, 20), 0);
  assert.equal(dropsFor(0, 46, 40, 20), 0);
});

test("both ways fit together", () => {
  for (const target of [40, 43, 46, 50]) {
    assert.ok(Math.abs(dilutedAbv(30, 58.4, dropsFor(30, 58.4, target, 20), 20) - target) <= 0.1);
  }
});
