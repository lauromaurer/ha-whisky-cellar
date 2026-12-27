// Free-text country ("Schottland", "Scotland", "GB") → the country's name in the world map
// (world-atlas, English). Uses the browser's own country names,
// so there is only a short list to maintain.

/** world-atlas spells some countries differently from Intl.DisplayNames ("en"). */
const ATLAS_ALIAS: Record<string, string> = {
  "United States": "United States of America",
  "Türkiye": "Turkey",
  "North Macedonia": "Macedonia",
  "Bosnia & Herzegovina": "Bosnia and Herz.",
  "Dominican Republic": "Dominican Rep.",
  "Central African Republic": "Central African Rep.",
  "Myanmar (Burma)": "Myanmar",
};

/** Names the browser does not know: the countries of the United Kingdom, and common short forms. */
const EXTRA: Record<string, string> = {
  schottland: "GB", scotland: "GB", "écosse": "GB", scozia: "GB", escocia: "GB", england: "GB", wales: "GB",
  nordirland: "GB", "northern ireland": "GB", uk: "GB", grossbritannien: "GB", "great britain": "GB",
  usa: "US", "u.s.a.": "US", amerika: "US", "republic of ireland": "IE", eire: "IE", "südafrika": "ZA",
  tschechien: "CZ", holland: "NL", korea: "KR",
};

const LANGS = ["de", "en", "fr", "it", "es"];
let lookup: Map<string, string> | null = null;

function normalise(text: string): string {
  return text.trim().toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
}

function build(): Map<string, string> {
  const map = new Map<string, string>();
  const english = new Intl.DisplayNames(["en"], { type: "region", fallback: "none" });
  const others = LANGS.map((l) => new Intl.DisplayNames([l], { type: "region", fallback: "none" }));
  const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  for (const a of letters) {
    for (const b of letters) {
      const code = a + b;
      const en = english.of(code);
      if (!en) continue;
      const atlas = ATLAS_ALIAS[en] ?? en;
      map.set(normalise(code), atlas);
      for (const names of others) {
        const name = names.of(code);
        if (name) map.set(normalise(name), atlas);
      }
    }
  }
  for (const [word, code] of Object.entries(EXTRA)) {
    const en = english.of(code);
    if (en) map.set(normalise(word), ATLAS_ALIAS[en] ?? en);
  }
  return map;
}

/** The world map's name for this country text, or null if unknown. */
export function atlasCountry(text: string): string | null {
  if (!text.trim()) return null;
  lookup ??= build();
  return lookup.get(normalise(text)) ?? null;
}
