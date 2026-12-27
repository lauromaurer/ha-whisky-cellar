import assert from "node:assert/strict";
import { test } from "node:test";
import { parseChangelog } from "../src/lib/changelog.ts";

const SAMPLE = `# Changelog

## 0.5.0b1 (beta)

Tastings and cellar value.

- Rate a dram with 1–5 stars right after pouring,
  or later in the Tastings tab
- Tastings tab: filter by stars

## 0.4.0b2 (beta)

- History
`;

test("each '## ' heading becomes a version with its text and bullet points", () => {
  assert.deepEqual(parseChangelog(SAMPLE), [
    {
      version: "0.5.0b1 (beta)",
      intro: ["Tastings and cellar value."],
      items: ["Rate a dram with 1–5 stars right after pouring, or later in the Tastings tab", "Tastings tab: filter by stars"],
    },
    { version: "0.4.0b2 (beta)", intro: [], items: ["History"] },
  ]);
});

test("an empty or headless file gives no versions", () => {
  assert.deepEqual(parseChangelog(""), []);
  assert.deepEqual(parseChangelog("# Changelog\n\nnothing yet\n"), []);
});
