# Whiskykeller / Whisky Cellar

A home whisky collection inside Home Assistant: which bottles there are, how full they are, where they stand, how they tasted, and which whisky fits the evening.
Terms are given as **German / English**; the UI uses both, the code uses the English term.

## Whisky and bottles

**Whisky / Whisky**:
One whisky as it was bottled: Distillery, Bottler, Name, Age, Batch and Distilled year. Another batch or age is another Whisky. Always spelled "Whisky", also for bourbon and rye; the plural is "Whiskys / Whiskies".
_Avoid_: Artikel, item, product, entry

**Flasche / Bottle**:
One physical bottle of a Whisky, with its own size, Level, price and place. A Whisky has zero or more Bottles.
_Avoid_: Stück, unit, quantity, stock

**Keller / Cellar**:
The whole collection: all sealed and open Bottles, placed or not. Only these count towards a Whisky's Bottle count.
_Avoid_: Vorrat, stock, inventory; Cabinet (one piece of furniture)

**Verschlossen / Sealed**:
The state of a Bottle that was never opened. Its Level is its full size.
_Avoid_: Neu, new, closed

**Offen / Open**:
The state of a Bottle that has been opened and not finished. It keeps its place on the Shelf.
_Avoid_: Angebrochen, in use, active

**Leer / Finished**:
The state of a Bottle that is used up (button "Flasche ist leer / Bottle is empty"). It no longer counts and has no place, but stays in the database with its Tastings. Can be undone.
_Avoid_: Getrunken, consumed, deleted, removed

**Verschlossen aufbewahren / Keep sealed**:
A mark on a sealed Bottle: it cannot be opened and is never suggested until the mark is removed.
_Avoid_: Gesperrt, locked, reserved, investment

**Destillerie oder Marke / Distillery or brand** (code: `distillery`):
Who distilled the Whisky, or the brand for blends.
_Avoid_: Hersteller, producer, manufacturer

**Abfüller / Bottler**:
The independent bottler. Empty = the distillery bottled it itself.
_Avoid_: Händler, importer

**Typ / Type**:
What a Whisky is grouped and coloured by: Single Malt, Blended Malt, Blend, Bourbon, Rye or Andere / Other. Exactly one per Whisky.
_Avoid_: Art, kind, style, category

**Alter / Age**:
The age statement in years. Empty = no age statement.
_Avoid_: Jahrgang, vintage, maturity

**Destilliert / Distilled**, **Abgefüllt / Bottled**:
The years printed on the label. May be unknown.
_Avoid_: Jahrgang, vintage

**Batch / Batch**:
The batch or cask number of the bottling.
_Avoid_: Los, lot, serial number

**Flaschennummer / Bottle number**:
The number of one Bottle within a limited bottling, e.g. "123 / 600". Belongs to the Bottle.
_Avoid_: Batch

**Alkohol / Alcohol** (code: `abv`):
The alcohol by volume as bottled, e.g. 46 %.
_Avoid_: Stärke, strength, proof

**Fässer / Casks**:
The types of cask the Whisky matured in.
_Avoid_: Barrels, Holz, wood

**Rauchigkeit / Smokiness**:
How smoky it tastes, from 0 (not at all) to 5.
_Avoid_: Torf, peat, ppm

**Fassstärke / Cask strength**, **Nicht kühlfiltriert / Non-chill-filtered**, **Naturfarben / Natural colour**:
Facts from the label: yes, no or unknown.

**Profil / Profile**:
A short description of how a Whisky tastes and what it goes with: body, sweetness, spice and fruit (1–5), aromas, food and occasions, how to serve it, and a rough price estimate. Written by the AI, in German and English.
_Avoid_: Tasting note (that is written by a person, on a Dram), Beschreibung, description

## Level and tastings

**Füllstand / Level**:
How much is left in a Bottle, in ml. Goes down with each Pour and can be corrected by hand.
_Avoid_: Restmenge, rest, amount, volume

**Einschenken / Pour**:
Taking an amount from a Bottle for one Glass. Opens a sealed Bottle; takes at most what is left.
_Avoid_: Trinken, drink, consume

**Glas / Dram**:
One tasting from a Bottle, with or without a Pour: how much, how much water, and how it tasted (ADR 0004). A list of them is called **Degustationen / Tastings**.
_Avoid_: Shot, Portion, serving

**Bewertung / Rating**:
One to five stars on a Dram. A Whisky shows the average of all its rated Drams.
_Avoid_: Score, points, review

**Nase / Nose**, **Gaumen / Palate**, **Abgang / Finish** (code: `nose`, `palate`, `finish`):
What a person smelled and tasted, as text on a Dram. Not to be confused with a finished Bottle.

**Wassertropfen / Water drops**:
The number of drops of water added to a Dram. How many make 1 ml is a household preference.
_Avoid_: Verdünnung in ml, dilution

**Alkohol im Glas / Alcohol in the glass** (code: `drunk_abv`):
The alcohol of a Dram after adding water, calculated from the drops or the other way round.
_Avoid_: Trinkstärke, drinking strength

## Open bottles

**Haltbarkeit offen / Open advice** (code: `open_months`):
How many months an open Bottle that is at least half full stays good. Suggested by the AI; belongs to the Whisky. Shorter for a Bottle that is less than half or a quarter full.
_Avoid_: Ablaufdatum, expiry date, best before

**Bald austrinken / Finish soon**:
An open Bottle with at most one month left by its Open advice.
_Avoid_: Expiring, urgent

## 3D bottle

**Aussehen / Look** (code: `look`):
The measurements and colours a Whisky's 3D bottle is drawn from: shape, glass, liquid, cap and label. Written by the AI from the photos or set by hand; without one, the default for its Type (ADR 0006).
_Avoid_: Model, mesh, 3D file

**Produktbild / Product picture** (code: `look.model`):
A picture of the Whisky's bottle alone before a plain background, from the web or given by the user. Shape and surface of the 3D bottle are taken from it (ADR 0007).
_Avoid_: Foto, photo (that is the user's own Front or Back)

**Rundum-Fotos / Photos around** (code: `look.model.around`):
Eight to twelve photos of one bottle, taken while turning it. Shape and labels of the 3D bottle are measured from them (ADR 0008); they are not kept.
_Avoid_: Scan, 360°

**Vorderseite / Front**, **Rückseite / Back**:
The two photos of a Bottle taken during Capture. They are read by the AI and appear as labels on the 3D bottle.
_Avoid_: Bild, picture, image

## Storage layout

**Schrank / Cabinet**:
A piece of furniture where Bottles stand, with its own layout of one or more Shelves.
_Avoid_: Keller, cellar (the whole collection), rack, storage unit

**Tablar / Shelf**:
One level of a Cabinet (1 at the top) with its own capacity and an optional name; the finest location the app tracks (ADR 0003).
_Avoid_: Fach, Reihe, row, level (that is how full a Bottle is)

**Nicht platziert / Not placed**:
A Bottle in the cellar that has no Shelf yet, e.g. right after Capture.
_Avoid_: Unassigned, ohne Platz

**Zielbereich / Target range**:
The temperature range in °C a Cabinet should keep. Set by an administrator.

**Klima / Climate**:
The live temperature and humidity of a Cabinet, read from linked Home Assistant sensors and not stored (ADR 0005).
_Avoid_: Weather, history

## Activities

**Erfassung / Capture**:
Adding Bottles: photos of the front and back, the AI reads them, the user confirms, Bottles are saved.
_Avoid_: Import, Eingabe, entry

**Schnellerfassung / Quick capture**:
Capture in two steps for many Bottles: first only photos and quantities, the AI reads them in the background; the user checks each one later.
_Avoid_: Bulk import, scan mode

**Zu prüfen / Pending capture**:
A quick-capture entry (photos, quantity, AI reading) that is not yet saved as Bottles of a Whisky.
_Avoid_: Draft, inbox, queue item

**Doppelter Whisky / Duplicate**:
A captured whisky that already exists (same Distillery, Bottler, Name, Age, Batch and Distilled year); its Bottles are added to the existing Whisky instead.
_Avoid_: Match, copy

**Welcher Whisky? / Which whisky?** (code: Pairing):
Asking which Whiskies from the cellar fit a mood, occasion, food or cigar, neat or in a cocktail. One AI call; Bottles to keep sealed are not offered, open ones come first. Answers with up to three Suggestions.
_Avoid_: Recommendation engine, matching

**Vorschlag / Suggestion** (code: Pick):
One Whisky a Pairing proposes, with how it tastes, why it fits, a rule of thumb, how to serve it and where its Bottles stand.
_Avoid_: Result, hit, match

**KI-Aufruf / AI call**:
One request to the AI. Counts against the Daily AI limit.
_Avoid_: Request, query, prompt

**KI-Anbieter / AI provider**:
The service that answers AI calls: Home Assistant's AI Task, or Anthropic directly with the app's own API key.
_Avoid_: Backend, LLM, model (a model is what a provider runs)

**Tageslimit / Daily AI limit**:
The maximum number of AI calls per day, set in the app options. When reached, the app keeps working without AI.
_Avoid_: Quota, budget, cap
