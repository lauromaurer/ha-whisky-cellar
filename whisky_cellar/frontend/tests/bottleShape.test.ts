import assert from "node:assert/strict";
import { test } from "node:test";
import type { BottleLook } from "../src/lib/api.ts";
import {
  DEFAULT_LOOKS, GLASS_TOP, crossSection, fractionForHeight, fullHeight, heightForFraction, lookOf, levelForKey, outline, radiusAt, tidyLook,
} from "../src/lib/bottleShape.ts";

const base = DEFAULT_LOOKS.single_malt;
const round: BottleLook = { ...base, section: "round" };
const square: BottleLook = { ...base, section: "square" };
const steps = Array.from({ length: 101 }, (_, i) => i / 100);
const close = (a: number, b: number, off = 1e-6) => assert.ok(Math.abs(a - b) <= off, `${a} is not ${b}`);

test("every type has a standard look that is already valid", () => {
  for (const [type, look] of Object.entries(DEFAULT_LOOKS)) assert.deepEqual(tidyLook(look), look, type);
});

test("a whisky without a look gets the standard of its type", () => {
  assert.deepEqual(lookOf({ type: "bourbon", look: null }), DEFAULT_LOOKS.bourbon);
  assert.deepEqual(lookOf({ type: "bourbon", look: square }), square);
});

test("the outline runs from the floor to the rim, as wide as the look says", () => {
  for (const shoulder_round of [0, 0.5, 1]) {
    const look = { ...round, shoulder_round };
    const points = outline(look);
    assert.equal(points[0][1], 0);
    close(points.at(-1)![1], GLASS_TOP);
    for (let i = 1; i < points.length; i++) assert.ok(points[i][1] >= points[i - 1][1], "heights never go down");
    close(radiusAt(look, look.shoulder_height / 2), look.body_width / 2);
    close(radiusAt(look, look.neck_height + 0.005), look.neck_width / 2, 1e-3);
  }
});

test("a rounder shoulder is wider halfway up", () => {
  const middle = (round.shoulder_height + round.neck_height) / 2;
  assert.ok(radiusAt({ ...round, shoulder_round: 1 }, middle) > radiusAt({ ...round, shoulder_round: 0 }, middle));
});

for (const [name, look] of [["round", round], ["square", square], ["steep", { ...round, shoulder_round: 0 }]] as const) {
  test(`${name}: the level rises with the fraction, from the base to the neck`, () => {
    const heights = steps.map((f) => heightForFraction(look, f));
    assert.ok(heights[0] > 0 && heights[0] < 0.08, "the thick base holds no whisky");
    close(heights[100], fullHeight(look));
    assert.ok(heights[100] > look.neck_height && heights[100] < GLASS_TOP);
    for (let i = 1; i < heights.length; i++) assert.ok(heights[i] > heights[i - 1]);
  });

  test(`${name}: height and fraction are the inverse of each other`, () => {
    for (const f of steps) close(fractionForHeight(look, heightForFraction(look, f)), f, 1e-6);
  });
}

test("fraction means volume: half the whisky is below the middle of the filled height", () => {
  for (const look of [round, square]) {
    const [bottom, top] = [heightForFraction(look, 0), heightForFraction(look, 1)];
    assert.ok(heightForFraction(look, 0.5) < (bottom + top) / 2 - 0.02);
    // In the straight body the same amount is always the same height.
    const slice = (f: number) => heightForFraction(look, f + 0.1) - heightForFraction(look, f);
    close(slice(0.2), slice(0.4), 1e-3);
  }
});

test("a neck holds little: the first pour sinks further than one from the body", () => {
  const drop = (from: number) => heightForFraction(round, from) - heightForFraction(round, from - 0.05);
  assert.ok(drop(1) > drop(0.5) * 1.5);
});

test("outside the range the level stays at the ends", () => {
  close(heightForFraction(round, -1), heightForFraction(round, 0));
  close(heightForFraction(round, 2), heightForFraction(round, 1));
  assert.equal(fractionForHeight(round, 0), 0);
  assert.equal(fractionForHeight(round, 1), 1);
});

test("the cross-section goes once around, starting in the middle of the front", () => {
  const start = crossSection(1, 0.35, 0);
  close(start.x, 0); close(start.z, 1); close(start.nz, 1);
  const right = crossSection(1, 0.35, 0.25);
  close(right.x, 1); close(right.z, 0); close(right.nx, 1);
  const back = crossSection(1, 1, 0.5);
  close(back.x, 0); close(back.z, -1);
  for (const f of steps) {
    const p = crossSection(1, 1, f);
    close(Math.hypot(p.x, p.z), 1);
    const q = crossSection(1, 0.35, f);
    assert.ok(Math.max(Math.abs(q.x), Math.abs(q.z)) <= 1 + 1e-9);
    close(Math.hypot(q.nx, q.nz), 1);
  }
});

test("tidying keeps the parts of a bottle in order", () => {
  const odd = tidyLook({
    ...round, body_width: 3, shoulder_height: 0.9, neck_height: 0.4, neck_width: 0.3, label_bottom: 0.7, label_top: 0.2, label_wrap: 0,
  });
  assert.equal(odd.body_width, 0.7);
  assert.ok(odd.shoulder_height <= 0.85 && odd.neck_height > odd.shoulder_height && odd.neck_height <= 0.92);
  assert.ok(odd.label_bottom < odd.label_top);
  assert.equal(odd.label_wrap, 0.2);
  assert.ok(tidyLook({ ...round, body_width: 0.2, neck_width: 0.3 }).neck_width < 0.2);
});

test("every arrow key press changes the saved level, in small bottles too", () => {
  for (const size of [20, 50, 60, 200, 350, 500, 700, 1000]) {
    const step = Math.max(0.01, 1 / size);
    const grain = size >= 500 ? 5 : 1; // what the page saves
    const saved = (fraction: number) => Math.round((fraction * size) / grain) * grain;
    for (let ml = grain; ml < size; ml += grain) {
      assert.ok(saved(levelForKey(ml / size, "ArrowDown", step)!) < ml, `${ml} of ${size} ml down`);
      assert.ok(saved(levelForKey(ml / size, "ArrowUp", step)!) > ml, `${ml} of ${size} ml up`);
    }
  }
});

test("keys: 1 % without a step, 10 % by page, the ends, and never beyond", () => {
  close(levelForKey(0.5, "ArrowUp")!, 0.51);
  close(levelForKey(0.5, "ArrowLeft")!, 0.49);
  close(levelForKey(0.5, "PageDown")!, 0.4);
  assert.equal(levelForKey(0.5, "Home"), 0);
  assert.equal(levelForKey(0.5, "End"), 1);
  assert.equal(levelForKey(0.02, "ArrowDown", 0.05), 0);
  assert.equal(levelForKey(0.98, "PageUp"), 1);
  assert.equal(levelForKey(0.5, "a"), null);
});

test("a bottle measured from its product picture uses that outline and level", () => {
  const measured = Array.from({ length: 121 }, (_, i) => (i < 80 ? 0.15 : 0.05));
  const look = { ...DEFAULT_LOOKS.bourbon, model: { skin: "skin-0123456789abcdef.jpg", around: false, source: "", outline: measured, fill: 0.75, cap: 0.85 } };

  assert.equal(radiusAt(look, 0.3), 0.15);
  assert.equal(radiusAt(look, 0.9), 0.05);
  assert.equal(heightForFraction(look, 1), 0.75);
  assert.ok(heightForFraction(look, 0.5) < heightForFraction(DEFAULT_LOOKS.bourbon, 1));
  assert.ok(Math.abs(fractionForHeight(look, heightForFraction(look, 0.4)) - 0.4) < 0.001);
  assert.deepEqual(tidyLook(look).model, look.model);
});
