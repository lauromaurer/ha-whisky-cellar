import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { atlasCountry } from "../src/lib/countries.ts";

const atlas = JSON.parse(readFileSync(new URL("../node_modules/world-atlas/countries-110m.json", import.meta.url), "utf8"));
const onMap = new Set<string>(
  atlas.objects.countries.geometries.map((g: { properties: { name: string } }) => g.properties.name),
);

test("every whiskey country is found on the map, in German and English", () => {
  const names = [
    ["Schottland", "Scotland"], ["Irland", "Ireland"], ["Nordirland", "Northern Ireland"], ["England", "England"], ["Wales", "Wales"],
    ["Vereinigtes Königreich", "United Kingdom"], ["Vereinigte Staaten", "United States"], ["Kanada", "Canada"], ["Japan", "Japan"],
    ["Taiwan", "Taiwan"], ["Indien", "India"], ["Australien", "Australia"], ["Neuseeland", "New Zealand"], ["Südafrika", "South Africa"],
    ["Israel", "Israel"], ["Südkorea", "South Korea"], ["China", "China"], ["Schweiz", "Switzerland"], ["Deutschland", "Germany"],
    ["Österreich", "Austria"], ["Frankreich", "France"], ["Italien", "Italy"], ["Spanien", "Spain"], ["Niederlande", "Netherlands"],
    ["Belgien", "Belgium"], ["Schweden", "Sweden"], ["Norwegen", "Norway"], ["Dänemark", "Denmark"], ["Finnland", "Finland"],
    ["Island", "Iceland"], ["Tschechien", "Czechia"], ["Mexiko", "Mexico"],
  ];
  for (const [de, en] of names) {
    const found = atlasCountry(en);
    assert.ok(found && onMap.has(found), `${en} → ${found}`);
    assert.equal(atlasCountry(de), found, de);
  }
});

test("short and informal names", () => {
  assert.equal(atlasCountry("USA"), "United States of America");
  assert.equal(atlasCountry("U.S.A."), "United States of America");
  assert.equal(atlasCountry("UK"), "United Kingdom");
  assert.equal(atlasCountry("Grossbritannien"), "United Kingdom");
  assert.equal(atlasCountry("schottland "), "United Kingdom");
  assert.equal(atlasCountry("Écosse"), "United Kingdom");
  assert.equal(atlasCountry("Atlantis"), null);
  assert.equal(atlasCountry(" "), null);
});
