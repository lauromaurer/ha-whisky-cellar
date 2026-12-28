# Changelog

## 0.1.0b4 (beta)

- "Photograph all around": for whiskies without a product picture, take 8 photos while turning the bottle.
  The app measures its shape, joins the labels around the whole bottle and evens out the light. You find it
  under "Adjust 3D bottle". It works for round bottles and also with Home Assistant's own AI
- The bottle can now show its real back label

## 0.1.0b3 (beta)

- 3D bottles that look like the real ones: the app searches the web for the whisky's product picture and
  takes the exact shape, glass and label from it. The level, dragging and pouring work as before
- The search needs the AI with your own Anthropic API key. If no picture fits, the bottle is built from
  your photos as before, now with the label at its measured width instead of an estimate
- "Adjust 3D bottle": use your own product picture, as a link or a file; this also works without AI
- Existing whiskies: tap "Find a product picture and build the bottle" there once

## 0.1.0b2 (beta)

- The app is now spelled "Whisky" everywhere. Its internal name changed too, so Home Assistant treats it as a
  new app: uninstall 0.1.0b1 and install this one

## 0.1.0b1 (beta)

First beta.

- Capture whiskies by photo of the front and back of the bottle (the AI reads the labels and writes a
  profile) or by hand; quick capture for many bottles; duplicates are recognised
- 3D bottles: the AI builds each bottle's look from its photos; adjust it by hand, or use the default
  for its type
- Fill level: drag it up or down on the bottle, or pour an adjustable amount, with undo
- Tastings: stars, nose, palate, finish and a note for every glass, with drops of water and the
  resulting alcohol; the app calculates one from the other
- Open bottles: the AI estimates how long a bottle stays good after opening; the app marks the ones to
  finish soon, earlier when a bottle is nearly empty
- Keep sealed: bottles with this mark cannot be opened by mistake and are never suggested
- Overview with a 3D scroll-through, filters by type, smokiness and country
- Storage view with cabinets; every cabinet has its own shelves, each with its own capacity. Place, move
  and find bottles; add further cabinets at any time, also from a photo
- Link Home Assistant temperature and humidity sensors to a cabinet: live values, and whether the
  temperature is in the target range
- "Which whisky?": up to three whiskies from your cellar for a mood, occasion, food or cigar, neat or
  in a cocktail; earlier questions stay available
- Statistics with map and the value of your bottles
- Settings: choose or switch off the AI, ZIP backup and restore, Excel export, info and changelog
