-- Whiskey: one whiskey as bottled (distillery, bottler, name, age, batch, distilled year). See GLOSSARY.md.
CREATE TABLE whiskey (
    id                  INTEGER PRIMARY KEY,
    distillery          TEXT    NOT NULL,              -- or the brand, for blends
    bottler             TEXT    NOT NULL DEFAULT '',   -- independent bottler, '' = the distillery itself
    name                TEXT    NOT NULL DEFAULT '',
    type                TEXT    NOT NULL CHECK (type IN
                            ('single_malt', 'blended_malt', 'blend', 'bourbon', 'rye', 'other')),
    country             TEXT    NOT NULL DEFAULT '',
    region              TEXT    NOT NULL DEFAULT '',
    age_years           INTEGER CHECK (age_years IS NULL OR age_years BETWEEN 1 AND 100),  -- NULL = no age statement
    abv                 REAL    CHECK (abv IS NULL OR abv BETWEEN 20 AND 95),              -- % vol
    casks               TEXT    NOT NULL DEFAULT '',   -- e.g. "Bourbon, Oloroso Sherry"
    smokiness           INTEGER CHECK (smokiness IS NULL OR smokiness BETWEEN 0 AND 5),    -- 0 = none
    distilled_year      INTEGER CHECK (distilled_year IS NULL OR distilled_year BETWEEN 1800 AND 2200),
    bottled_year        INTEGER CHECK (bottled_year IS NULL OR bottled_year BETWEEN 1800 AND 2200),
    batch               TEXT    NOT NULL DEFAULT '',   -- batch or cask number
    cask_strength       INTEGER CHECK (cask_strength IN (0, 1)),       -- NULL = unknown
    non_chill_filtered  INTEGER CHECK (non_chill_filtered IN (0, 1)),
    natural_colour      INTEGER CHECK (natural_colour IN (0, 1)),
    notes               TEXT    NOT NULL DEFAULT '',
    created_at          TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    label_image         TEXT,                          -- photo of the bottle's front, NULL = none
    back_label_image    TEXT,                          -- photo of its back
    profile             TEXT,                          -- JSON, NULL = none yet
    profile_status      TEXT,                          -- pending | ok | failed | limit | unavailable
    open_months         INTEGER,                       -- an open, fairly full bottle stays good this long (AI)
    look                TEXT,                          -- JSON BottleLook for the 3D bottle, NULL = default by type
    look_status         TEXT                           -- as profile_status
);

-- Cabinet and its Shelves: every Cabinet has its own layout (ADR 0003).
-- Optional climate connector: Home Assistant sensor entities, empty = no sensor.
CREATE TABLE cabinet (
    id                  INTEGER PRIMARY KEY,
    name                TEXT    NOT NULL,
    sort                INTEGER NOT NULL DEFAULT 0,
    target_temp_low     INTEGER NOT NULL DEFAULT 12,   -- °C
    target_temp_high    INTEGER NOT NULL DEFAULT 22,
    humidity_entity     TEXT    NOT NULL DEFAULT '',
    temperature_entity  TEXT    NOT NULL DEFAULT '',
    CHECK (target_temp_low <= target_temp_high)
);

CREATE TABLE shelf (
    id          INTEGER PRIMARY KEY,
    cabinet_id  INTEGER NOT NULL REFERENCES cabinet (id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,                      -- 1 = top
    name        TEXT    NOT NULL DEFAULT '',
    capacity    INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 200)
);
CREATE INDEX shelf_cabinet ON shelf (cabinet_id, position);

-- Bottle: one physical bottle (ADR 0001). An open Bottle keeps its place on the Shelf.
CREATE TABLE bottle (
    id             INTEGER PRIMARY KEY,
    whiskey_id     INTEGER NOT NULL REFERENCES whiskey (id) ON DELETE CASCADE,
    size_ml        INTEGER NOT NULL DEFAULT 700 CHECK (size_ml BETWEEN 20 AND 5000),
    level_ml       INTEGER NOT NULL,                   -- what is left in it
    price          REAL,                               -- paid for this bottle, CHF
    bottle_number  TEXT    NOT NULL DEFAULT '',        -- e.g. "123 / 600"
    keep_sealed    INTEGER NOT NULL DEFAULT 0 CHECK (keep_sealed IN (0, 1)),
    added_at       TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    added_by       TEXT    NOT NULL DEFAULT '',
    state          TEXT    NOT NULL DEFAULT 'sealed' CHECK (state IN ('sealed', 'open', 'finished')),
    opened_at      TEXT,
    opened_by      TEXT    NOT NULL DEFAULT '',
    finished_at    TEXT,
    finished_by    TEXT    NOT NULL DEFAULT '',
    shelf_id       INTEGER REFERENCES shelf (id),
    -- Place and level of a finished Bottle before it was finished, for undo.
    prev_shelf_id  INTEGER REFERENCES shelf (id) ON DELETE SET NULL,
    prev_level_ml  INTEGER,
    CHECK (level_ml BETWEEN 0 AND size_ml),
    CHECK (state <> 'sealed' OR level_ml = size_ml),
    CHECK (state <> 'finished' OR (level_ml = 0 AND shelf_id IS NULL)),
    CHECK ((state = 'sealed') = (opened_at IS NULL)),
    CHECK ((state = 'finished') = (finished_at IS NOT NULL)),
    CHECK (keep_sealed = 0 OR state = 'sealed')
);
CREATE INDEX bottle_whiskey_id ON bottle (whiskey_id);
CREATE INDEX bottle_shelf_id ON bottle (shelf_id);

-- Dram: one tasting from a Bottle; what was poured, how it was diluted, and how it tasted (ADR 0004).
CREATE TABLE dram (
    id           INTEGER PRIMARY KEY,
    bottle_id    INTEGER NOT NULL REFERENCES bottle (id) ON DELETE CASCADE,
    at           TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    by_user      TEXT    NOT NULL DEFAULT '',
    amount_ml    INTEGER NOT NULL DEFAULT 0 CHECK (amount_ml BETWEEN 0 AND 5000),  -- taken from the level
    water_drops  INTEGER CHECK (water_drops IS NULL OR water_drops BETWEEN 0 AND 1000),
    drunk_abv    REAL    CHECK (drunk_abv IS NULL OR drunk_abv BETWEEN 1 AND 95),  -- after adding water
    rating       INTEGER CHECK (rating IS NULL OR rating BETWEEN 1 AND 5),
    nose         TEXT    NOT NULL DEFAULT '',
    palate       TEXT    NOT NULL DEFAULT '',
    finish       TEXT    NOT NULL DEFAULT '',
    note         TEXT    NOT NULL DEFAULT ''
);
CREATE INDEX dram_bottle_id ON dram (bottle_id);

-- Household preferences (one row): usual pour and the size of a water drop.
CREATE TABLE preference (
    id            INTEGER PRIMARY KEY CHECK (id = 1),
    pour_ml       INTEGER NOT NULL DEFAULT 40 CHECK (pour_ml BETWEEN 5 AND 200),
    drops_per_ml  REAL    NOT NULL DEFAULT 20 CHECK (drops_per_ml BETWEEN 5 AND 60)
);
INSERT INTO preference (id) VALUES (1);

-- Quick capture: photos and quantity, read by the AI in the background, checked later.
CREATE TABLE capture (
    id          INTEGER PRIMARY KEY,
    created_at  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by  TEXT    NOT NULL DEFAULT '',
    front       TEXT    NOT NULL,                      -- photo file name (labels folder)
    back        TEXT,
    count       INTEGER NOT NULL,
    size_ml     INTEGER NOT NULL DEFAULT 700,
    lang        TEXT    NOT NULL DEFAULT 'de',
    status      TEXT    NOT NULL DEFAULT 'pending',    -- pending | reading | ready | failed | limit | unavailable
    fields      TEXT    NOT NULL DEFAULT '{}',         -- JSON: suggested whiskey fields
    profile     TEXT,                                  -- JSON: ProfileDraft
    detail      TEXT    NOT NULL DEFAULT ''
);

-- Daily AI limit: number of AI calls made per (local) day.
CREATE TABLE ai_call (
    day    TEXT    PRIMARY KEY,                        -- YYYY-MM-DD
    count  INTEGER NOT NULL
);

-- Suggestion history, shared by the household. Only the AI's texts are kept.
CREATE TABLE pairing (
    id        INTEGER PRIMARY KEY,
    asked_at  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    asked_by  TEXT    NOT NULL DEFAULT '',
    question  TEXT    NOT NULL DEFAULT '',             -- mood, occasion or food
    cigar     TEXT    NOT NULL DEFAULT '',             -- a cigar it should go with
    serve     TEXT    NOT NULL DEFAULT 'any' CHECK (serve IN ('any', 'neat', 'cocktail')),
    lang      TEXT    NOT NULL,
    picks     TEXT    NOT NULL DEFAULT '[]'            -- JSON: [{whiskey_id, taste, why, rule, serving}], best first
);
