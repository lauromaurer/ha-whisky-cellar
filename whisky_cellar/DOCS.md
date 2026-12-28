# Whiskykeller / Whisky Cellar

Open the app from the sidebar (**Whiskykeller**). Every Home Assistant user can use it; the
AI and data settings and the cabinet setup are for Home Assistant administrators.

A step-by-step guide is in the
[README on GitHub](https://github.com/lauromaurer/ha-whisky-cellar#how-to-use-it).

## Configuration

| Option | Meaning |
| --- | --- |
| `ai_daily_limit` | Maximum AI calls per day (label reading, profiles, 3D looks, cabinet from photo, suggestions, system check). When reached, the app keeps working without AI. `0` allows none. Default 30. |
| `ai_task_entity` | AI Task entity used for AI features, e.g. `ai_task.claude_ai_task`. Leave empty if Home Assistant has exactly one AI Task entity; with several, choose one here. |

## Bottles, levels and tastings

- **3D bottle**: a whisky's page shows its bottle in 3D. With your own Anthropic
  API key, the AI searches the web for the whisky's product picture, and the app takes shape, glass
  and label from it. If none fits, the bottle is built from your front photo (and back photo if you
  have one). That is two to three AI calls per whisky, on top of reading the labels. Home Assistant's
  AI cannot search the web, so there the photos are used (one call).
- **Photograph all around** (under **Adjust 3D bottle**): for whiskies without a product picture. Put the
  bottle on a table in even light. Hold the phone upright, level with the middle of the bottle, with some
  distance (2x zoom helps), and take 8 to 12 photos from the same place, front first, turning the bottle by
  an eighth each time in the same direction. Building takes one to three minutes and two AI calls, with
  either AI. It does not work for square bottles.
- **Adjust 3D bottle**: use a product picture of your own, as a link or a file (one bottle without its
  box, straight from the front, before a plain background), or correct the look by hand. Some shops
  turn the app away; saving their picture and choosing the file always works.
  Without a look, the bottle has the default shape for its type. A browser without 3D
  graphics (WebGL) shows a drawing instead, with the same functions.
- **Level**: drag the level of an open bottle up or down with a finger or the mouse, or with the
  keyboard, to match the real bottle.
- **Pour**: takes the chosen amount from the bottle and opens it if it was sealed. An empty level
  does not finish the bottle; confirm with **Bottle is empty**.
- **Tasting**: every glass can have stars, nose, palate, finish and a note, plus the drops of water
  added and the resulting alcohol. Enter one of the two and the app calculates the other. It counts
  20 drops as 1 ml unless you change that in the settings; the result is an approximation, because drops differ
  with the pipette.
- **How long an open bottle stays good**: an estimate by the AI for a bottle that is at least half
  full. Below half the time counts half, below a quarter a quarter. The app marks a bottle to
  finish soon when at most one month is left.
- **Keep sealed**: a bottle with this mark cannot be opened until you remove the mark, and it is
  never suggested.

## Cabinets and sensors (administrators)

**Set up cabinets** in the **Cabinet** tab holds the layout: cabinets with their shelves, from top
to bottom, each with its own capacity. Add as many cabinets as you like.

To show the climate of a cabinet, link a sensor to it:

1. Add the sensor to Home Assistant first, with any integration (Zigbee, Bluetooth, Wi-Fi …).
   It must be a `sensor.*` entity with the device class *temperature* or *humidity*.
2. In **Set up cabinets**, change the cabinet and choose its temperature sensor and, if you have
   one, its humidity sensor. Set the target range for the temperature in °C (12–22 °C to begin
   with).
3. The **Cabinet** tab now shows the live values and whether the temperature is in range.

Values are read live from Home Assistant and not stored by the app. A sensor that does not
answer is shown as unavailable. The app sends no notifications. Without a sensor, everything
else works the same.

## Settings

**Preferences** (for everyone): the usual pour (40 ml to begin with) and how many drops of water make
1 ml. They apply to the whole household.

**AI** (administrators)
- **Use AI**: off = the app makes no AI calls at all; whiskies are captured by hand and AI
  actions are hidden or greyed out.
- **Home Assistant AI Task**: uses the AI set up in Home Assistant (option `ai_task_entity`).
- **Anthropic (own API key)**: talks to Claude directly with a key just for this app, so its
  costs are visible separately. Create the key at console.anthropic.com → API Keys and paste
  it here. It is stored in the app's data folder (included in Home Assistant backups) and
  never shown again in full.
- **Model**: Claude Haiku 5.5 (default, cheapest), Sonnet 5.5 or Opus 5.5.
- **Test connection** and the **System check** (Home Assistant reachable, AI Task entity
  present, structured answers, image attachments; two small AI calls) help when something
  does not work.

**Data** (administrators)
- **Download backup**: a ZIP with whiskies, bottles, tastings, cabinets, photos and AI settings.
  The API key is never included.
- **Download Excel**: one row per bottle (whisky, size, level, state, price, place) and a second
  sheet with all tastings.
- **Restore**: choose a ZIP backup of this app. It is checked first; after you confirm, the
  current state is saved as a safety copy in the app's data folder (`restore-safety`, the
  newest three are kept) and then everything is replaced. Your API key stays.

**Info** (for everyone): version, links and changelog.
