// Suggestion sheet: quick chips that put a word into the question or take it out.
// Plain logic without Svelte, checked by `npm test`.

import type { Bottle, PairingEntry, Serve } from "./api";

/** The chips, as translation keys under "pairing.chip.": moods, occasions and food. */
export const PAIRING_CHIPS = [
  "fireplace", "afterDinner", "summer", "guests", "special", "smoky", "gentle", "chocolate", "cheese", "dessert",
] as const;

export const SERVES: Serve[] = ["any", "neat", "cocktail"];

type Ask = Pick<PairingEntry, "question" | "cigar" | "serve">;

/** The app needs at least one of a text, a cigar, or a wish how to serve it. */
export function askable({ question, cigar, serve }: Ask): boolean {
  return !!question.trim() || !!cigar.trim() || serve !== "any";
}

/** A question as the history shows it: "Dessert · zu Maduro · pur". */
export function askedText(
  { question, cigar, serve }: Ask,
  words: { cigar: (name: string) => string; serve: Record<Exclude<Serve, "any">, string> },
): string {
  return [question, cigar && words.cigar(cigar), serve === "any" ? "" : words.serve[serve]].filter(Boolean).join(" · ");
}

function escape(word: string): string {
  return word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** The word on its own (not inside another word), any case; letters include umlauts. */
function wordPattern(word: string): RegExp {
  return new RegExp(`(^|[^\\p{L}])${escape(word)}(?=$|[^\\p{L}])`, "iu");
}

export function hasChip(text: string, word: string): boolean {
  return wordPattern(word).test(text);
}

/** Add the chip's word ("…, Dessert") or, if it is already there, remove it. */
export function toggleChip(text: string, word: string): string {
  if (hasChip(text, word)) {
    return text
      .replace(wordPattern(word), "$1")
      .replace(/\s*,\s*(,\s*)+/g, ", ") // a comma left twice
      .replace(/\s{2,}/g, " ")
      .replace(/^[\s,]+|[\s,]+$/g, "");
  }
  const rest = text.replace(/[\s,]+$/, "");
  return rest ? `${rest}, ${word}` : word;
}

/** Which of a suggested whiskey's Bottles to pour from: an open one with
 *  something left, else a sealed one that may be opened. */
export function bottleToPour<T extends Pick<Bottle, "id" | "state" | "keep_sealed" | "level_ml">>(bottles: T[], openId: number | undefined): T | undefined {
  const open = bottles.filter((b) => b.state === "open" && b.level_ml > 0);
  return (
    open.find((b) => b.id === openId) ??
    open[0] ??
    bottles.find((b) => b.state === "sealed" && !b.keep_sealed)
  );
}
