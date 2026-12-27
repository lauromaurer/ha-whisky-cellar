import assert from "node:assert/strict";
import { test } from "node:test";
import { askable, askedText, bottleToPour, hasChip, toggleChip } from "../src/lib/pairing.ts";

test("a chip is added to an empty field", () => {
  assert.equal(toggleChip("", "Dessert"), "Dessert");
});

test("a chip is appended after what was typed, comma separated", () => {
  assert.equal(toggleChip("am Kamin", "Dessert"), "am Kamin, Dessert");
  assert.equal(toggleChip("Kaffee, ", "Süsses"), "Kaffee, Süsses");
});

test("tapping a chip again removes its word and the extra comma", () => {
  assert.equal(toggleChip("Dessert, Kaffee", "Dessert"), "Kaffee");
  assert.equal(toggleChip("Kaffee, Dessert", "Dessert"), "Kaffee");
  assert.equal(toggleChip("Dessert", "Dessert"), "");
  assert.equal(toggleChip("Kaffee, Dessert, Süsses", "Dessert"), "Kaffee, Süsses");
});

test("a chip counts as chosen when its word is in the text, ignoring case", () => {
  assert.equal(hasChip("spätes dessert am Kamin", "Dessert"), true);
  assert.equal(hasChip("Dessertwein", "Dessert"), false);
  assert.equal(hasChip("Süsses", "süsses"), true);
});

test("removing a typed word keeps the rest of the sentence", () => {
  assert.equal(toggleChip("spätes Dessert am Kamin", "Dessert"), "spätes am Kamin");
});

test("a chip of several words works the same", () => {
  assert.equal(toggleChip("Dessert", "Nach dem Essen"), "Dessert, Nach dem Essen");
  assert.equal(hasChip("Dessert, nach dem Essen", "Nach dem Essen"), true);
  assert.equal(toggleChip("Dessert, Nach dem Essen", "Nach dem Essen"), "Dessert");
});

test("a question needs a text, a cigar, or a wish how to serve it", () => {
  assert.equal(askable({ question: " ", cigar: "", serve: "any" }), false);
  assert.equal(askable({ question: "am Kamin", cigar: "", serve: "any" }), true);
  assert.equal(askable({ question: "", cigar: "Maduro", serve: "any" }), true);
  assert.equal(askable({ question: "", cigar: "", serve: "cocktail" }), true);
});

test("an earlier question is shown with its cigar and serve", () => {
  const words = { cigar: (name: string) => `zu ${name}`, serve: { neat: "pur", cocktail: "Cocktail" } };
  assert.equal(askedText({ question: "Dessert", cigar: "Maduro", serve: "neat" }, words), "Dessert · zu Maduro · pur");
  assert.equal(askedText({ question: "", cigar: "", serve: "cocktail" }, words), "Cocktail");
  assert.equal(askedText({ question: "Dessert", cigar: "", serve: "any" }, words), "Dessert");
});

test("pouring a suggestion takes the open bottle, else a sealed one that is not to be kept", () => {
  const bottle = (id: number, state: "sealed" | "open", keep_sealed = false) => ({ id, state, keep_sealed, level_ml: 700 });
  assert.equal(bottleToPour([bottle(1, "sealed"), bottle(2, "open"), bottle(3, "open")], 3)?.id, 3);
  assert.equal(bottleToPour([bottle(1, "sealed"), bottle(2, "open")], 9)?.id, 2, "the suggested one is gone meanwhile");
  assert.equal(bottleToPour([bottle(1, "sealed", true), bottle(2, "sealed")], undefined)?.id, 2);
  assert.equal(bottleToPour([bottle(1, "sealed", true)], undefined), undefined);
});

test("a bottle with nothing left is never the one to pour from", () => {
  const open = (id: number, level_ml: number) => ({ id, state: "open" as const, keep_sealed: false, level_ml });
  const sealed = { id: 9, state: "sealed" as const, keep_sealed: false, level_ml: 700 };
  assert.equal(bottleToPour([open(1, 0), open(2, 300)], 1)?.id, 2, "even when it was suggested");
  assert.equal(bottleToPour([open(1, 0), sealed], undefined)?.id, 9);
  assert.equal(bottleToPour([open(1, 0)], 1), undefined);
});
