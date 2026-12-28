# <img src="whisky_cellar/icon.png" width="44" height="44" alt="" align="top"> Whiskykeller / Whisky Cellar for Home Assistant

Keep track of your whiskies inside Home Assistant: what you have, **how full each bottle is**,
**where it stands**, how it **tasted**, and **which whisky fits this evening**. Made for a
wall-mounted tablet and the phone in your pocket, in German and English.

> Status: **0.1.0b4**, beta. Expect changes, and make a backup before updating.

<p align="center"><img src="docs/screenshots/overview.png" width="700" alt="The overview: bottles on a bar to swipe through in 3D, with filters"></p>
<p align="center">
  <img src="docs/screenshots/whisky.png" width="430" alt="A whisky's page: its 3D bottle with the level to drag, and the pour button">
  <img src="docs/screenshots/cabinet.png" width="200" alt="A cabinet shelf by shelf, with the level of every open bottle">
</p>

All screenshots show made-up whiskies.

## What it does

- **Capture by photo** – photograph the front and back of a bottle; the AI reads distillery,
  bottler, name, age, alcohol, casks and more, and writes a short profile (body, sweetness, spice,
  fruit, aromas, what it goes with). For stocking up there is **quick capture**: just photos and
  quantities, checked later.
- **Your bottles in 3D** – built from the whisky's product picture on the web, so shape, glass and
  label are the real ones, or from your own photos. Scroll through your collection in 3D.
- **Fill level** – drag the level on the bottle to match the real one, or tap **Pour** to take off
  an amount you choose.
- **Tastings** – stars, nose, palate, finish and a note for every glass. Do you add water? Note the
  drops, and the app calculates the alcohol in the glass, or the drops you need for the alcohol you
  want.
- **Open bottles** – see how long an open bottle should stay good and which ones to finish soon.
  Bottles you want to **keep sealed** are protected from opening.
- **See your real cabinets** – each cabinet has its own shelves, so whoever fetches a bottle knows
  where to look. A temperature and humidity sensor of Home Assistant can be linked.
- **"Which whisky?"** – name a mood, occasion, food or cigar; the app suggests up to three whiskies
  **from your own cellar**, open bottles first.
- **Statistics** – what you have by type and country, how it changes over time, where your whiskies
  come from, and what they are worth.
- **Your data stays yours** – everything lives in Home Assistant; backup as ZIP, export to
  Excel. AI can be switched off completely.

## How to use it

### 1. Install and set up the AI

Add this repository to Home Assistant, install **Whiskykeller / Whisky Cellar**, and open it
from the sidebar (see [Install](#install)). Administrators choose the AI in the settings
(**⚙ → AI**): the **AI Task of Home Assistant** (no extra key) or
**Anthropic with an own API key** (costs visible separately). The **System check** in the
same tab tests the connection. Prefer no AI at all? Switch **Use AI** off and capture by hand.

### 2. Set up your cabinet

In the **Cabinet** tab, **Set up cabinets** lets you add cabinets. A cabinet is a list of shelves
from top to bottom, each with its own capacity and, if you like, a name. Tip: photograph a cabinet
and the AI counts the shelves and estimates how many bottles fit.

Another cabinet later? Add it in the same place, with its own layout.

### 3. Link a temperature and humidity sensor (optional)

Any sensor that Home Assistant already knows can be linked, whichever way it is connected:

1. Add the sensor to Home Assistant and check that it shows up as a `sensor.*` entity with the
   device class *temperature* or *humidity*.
2. In **Set up cabinets**, change the cabinet and choose its temperature sensor and, if there is
   one, its humidity sensor.
3. Set the target range for the temperature (12–22 °C to begin with).

The **Cabinet** tab then shows the live values and whether the temperature is in range. Values are
read from Home Assistant when needed and not stored by the app; for a history, use the sensor's
own page in Home Assistant. There are no notifications.

### 4. Add bottles

Tap **+**. Photograph the front of the bottle (and the back if you like); the AI fills in the form,
you check it and choose how many bottles, their size and, if you like, the price you paid. A whisky
you already have is recognised, and the new bottles are added to it. Many at once? Use **Quick
capture**: photos and quantities now, checking later in **To check**.

### 5. See the bottle in 3D

Each whisky's page shows its bottle in 3D. When you add a whisky, the AI
searches the web for its product picture and the app takes shape, glass and label from it. If none fits,
the bottle is built from your photo of the front, which is less exact. **Adjust 3D bottle** has better ways:

- **Photograph all around**: put the bottle on a table and take 8 photos from the same place, turning it by
  an eighth each time. The app rebuilds the shape and the labels all around. For round bottles.
- **Product picture**: some shops turn the app away; save the picture from their page and choose the file,
  or paste a link.
- Correct the look by hand.

Without photos or AI, the bottle has the default shape for its type.

### 6. Put bottles in their place

In the **Cabinet** tab, place bottles on a shelf, move them, or see what stands where. The app knows
the shelf, not the exact spot on it. An open bottle keeps its place. Each whisky's page lists where
every bottle stands.

### 7. Pour, taste and rate

Choose a bottle and tap **Pour**. The amount is adjustable, and a sealed bottle is opened. Then add
stars and notes if you like, or undo the pour. With water: enter the drops and the app shows the
alcohol in the glass, or enter the alcohol you want and it shows the drops. The usual pour and the
size of a drop can be set under **⚙ → Preferences**. The same whisky can get
different ratings with and without water; its page shows the average and every tasting.

Is the level not quite right? Drag it up or down on the bottle.

### 8. Keep an eye on open bottles

The **Open bottles** tab lists every open bottle with its level and how long it should stay good. The less is
left in a bottle, the shorter that time. When a bottle is done, tap **Bottle is empty**; this can be
undone too. Mark a bottle **Keep sealed** if it should stay closed: it can then not be opened by
mistake and is never suggested.

### 9. Find the right whisky

Scroll through your bottles in 3D, or search and filter them by type, smokiness and country. Or ask
**Which whisky?**: say what mood you are in, what the occasion is, what you are eating or which
cigar you are smoking, and whether you want it neat or in a cocktail. The AI picks from your cellar,
prefers open bottles that should be finished soon, and explains its choice. Earlier questions stay
in the list, so you can look at an answer again any time.

### 10. Look at the statistics

The **Statistics** tab sums it up, including the value of your bottles (price paid, or the AI's
estimate; an open bottle counts by what is left in it).

### 11. Back up and export

Under **⚙ → Data**: download a **ZIP backup** (everything, including photos; never the API key)
or an **Excel list** of your bottles and tastings. A ZIP backup can be restored there too: it is
checked first, and the current state is saved as a safety copy before anything is replaced.
**Info** (tap the version at the bottom) shows what is new.

## Install

1. In Home Assistant go to **Settings → Apps → App store → ⋮ → Repositories**.
2. Add `https://github.com/lauromaurer/ha-whisky-cellar`.
3. Install **Whiskykeller / Whisky Cellar**, start it, and open it from the sidebar.

Home Assistant downloads a prebuilt image (aarch64 and amd64) that GitHub Actions builds from
this repository and publishes to `ghcr.io/lauromaurer/whisky-cellar`; nothing is compiled on
your device.

Every Home Assistant user can use the app; AI settings, cabinet setup, backup and restore are for
administrators. Make a Home Assistant backup before updating, as with any app.

## AI, privacy and cost

- AI is used for reading labels, writing profiles with advice for open bottles, building the 3D look
  of a bottle, counting a cabinet from a photo and suggesting a whisky. Every AI action is
  optional; the app works fully without AI, and **Use AI** switches it off.
- Building a 3D bottle takes **two to three more AI calls per whisky**: a web search for its product
  picture (Anthropic charges up to three searches, about 1 US cent each, plus tokens), choosing the picture,
  and, if none fits, building it from your photos. Without an own Anthropic key there is no web search
  and it is one call.
- Building a bottle from photos all around it takes **two AI calls**. The photos are deleted afterwards; only
  the unrolled labels are kept.
- For the product picture the app itself loads up to eight web pages found by the search. Those sites see
  your internet address, as if you had opened them in a browser. The picture stays in your Home Assistant.
  The 3D bottle itself is drawn by your browser and costs nothing.
- Only what the task needs is sent to the AI: photos, whisky information and your question. No
  names of household members.
- Price, storage time after opening and other figures from the AI are estimates, not information
  from the maker.
- A **daily AI limit** (app option `ai_daily_limit`, default 30) protects your budget.
- Photos are stored in `/media/whisky_cellar`, everything else in the app's data folder;
  both are part of Home Assistant backups.

## Development

| Part | Stack | Run locally |
| --- | --- | --- |
| Backend | Python 3.14, FastAPI, SQLite | `cd whisky_cellar/backend && uv run uvicorn app.server:app --port 8099` |
| Frontend | Svelte 5, Vite, three.js | `cd whisky_cellar/frontend && npm install && npm run dev` |

Tests: `uv run pytest` and `uv run mypy` in `backend/`; `npm test` and `npm run check` in
`frontend/`. After changing backend dependencies, refresh the pinned list used by the image:
`uv export --no-dev --no-emit-project --format requirements-txt > requirements.txt`.

Images are built by GitHub Actions on every push to `main` that changes the app. Bump `version`
in `whisky_cellar/config.yaml` to release. CI also scans the full git history for secrets with
[gitleaks](https://github.com/gitleaks/gitleaks). Terms are defined in the
[glossary](GLOSSARY.md), design decisions in [docs/adr](docs/adr).

## License

[MIT](LICENSE)
