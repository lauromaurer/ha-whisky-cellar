// All API URLs are relative ("api/...", no leading slash) so they resolve
// under Home Assistant's Ingress prefix.

export type CheckStatus = "ok" | "fail" | "skipped";
export interface Check {
  id: string;
  status: CheckStatus;
  detail: string;
}

/** What a Whisky is grouped and coloured by. */
export type WhiskyType = "single_malt" | "blended_malt" | "blend" | "bourbon" | "rye" | "other";

/** The editable fields of a Whisky (see GLOSSARY.md). */
export interface WhiskyFields {
  /** Distillery, or the brand for blends. */
  distillery: string;
  /** Independent bottler, "" = the distillery itself. */
  bottler: string;
  name: string;
  type: WhiskyType;
  country: string;
  region: string;
  /** null = no age statement. */
  age_years: number | null;
  /** % vol. */
  abv: number | null;
  /** Cask types, comma separated. */
  casks: string;
  /** 0 = none ... 5 = very smoky. */
  smokiness: number | null;
  distilled_year: number | null;
  bottled_year: number | null;
  /** Batch or cask number. */
  batch: string;
  /** null = unknown. */
  cask_strength: boolean | null;
  non_chill_filtered: boolean | null;
  natural_colour: boolean | null;
  notes: string;
}

export type ProfileStatus = "pending" | "ok" | "failed" | "limit" | "unavailable";

/** What a Whisky tastes like and goes with, in German and English. */
export interface Profile {
  /** Scales 1-5. */
  body: number | null;
  sweetness: number | null;
  spice: number | null;
  fruit: number | null;
  aromas: { de: string[]; en: string[] };
  /** Food, cigars and occasions it goes well with. */
  pairings: { de: string[]; en: string[] };
  /** How to serve it, e.g. neat, with a few drops of water. */
  serving: { de: string; en: string };
  summary: { de: string; en: string };
  /** The AI's rough price estimate for a full bottle of the usual size in CHF. */
  price_chf: { low: number; high: number } | null;
}

/** A crop of a photo as fractions of its width and height (0-1, left < right, top < bottom). */
export interface Crop {
  left: number;
  top: number;
  right: number;
  bottom: number;
}
/** How the 3D bottle looks; written by the AI from the photos, or by hand. All numbers are fractions of the bottle height unless stated. */
export interface BottleModel {
  /** Its picture, see `skinUrl`. */
  skin: string;
  /** The picture shows labels and cap all around the bottle (from the user's photos), not its front. */
  around: boolean;
  /** The page the picture comes from, "" = the user's own file. */
  source: string;
  /** Half widths from the floor to the top at even steps, as fractions of the height. */
  outline: number[];
  /** Height of the whisky in a full bottle. */
  fill: number;
  /** Lower edge of the closure and its capsule. */
  cap: number;
}

/** The surface of a bottle made from its product picture. */
export const skinUrl = (model: BottleModel): string => `api/whiskies/skins/${model.skin}`;

export interface BottleLook {
  /** Cross-section of the body. */
  section: "round" | "square";
  /** Body width (diameter), 0.2-0.7. */
  body_width: number;
  /** Height at which the straight body ends and the shoulder begins, 0.35-0.85. */
  shoulder_height: number;
  /** Height at which the shoulder ends and the neck begins, > shoulder_height, up to 0.92. */
  neck_height: number;
  /** Neck width (diameter), 0.08-0.3. */
  neck_width: number;
  /** Shoulder curve: 0 = straight slope, 1 = very round. */
  shoulder_round: number;
  glass: "clear" | "green" | "brown" | "black" | "blue";
  /** "#rrggbb" */
  liquid: string;
  cap: "cork" | "screw" | "wax";
  cap_colour: string;
  /** Where the label sits on the body: bottom and top height, and how far it wraps around, 0.2-1 of the circumference. */
  label_bottom: number;
  label_top: number;
  label_wrap: number;
  /** Paper colour, shown without a photo. */
  label_colour: string;
  /** The label within the front and back photo; null = no usable label in that photo. */
  front_crop: Crop | null;
  back_crop: Crop | null;
  /** Measured from a product picture; null = drawn from the numbers above. */
  model: BottleModel | null;
}

export interface Whisky extends WhiskyFields {
  id: number;
  /** Bottles in the cellar (sealed + open, not finished). */
  bottle_count: number;
  open_count: number;
  created_at: string;
  /** Relative URL of the front photo, null = no photo yet. */
  label_url: string | null;
  back_label_url: string | null;
  profile: Profile | null;
  profile_status: ProfileStatus | null;
  /** An open, at least half full bottle stays good this many months; null = no advice. */
  open_months: number | null;
  look: BottleLook | null;
  look_status: ProfileStatus | null;
  /** Average stars of all drams, null = none yet. */
  rating_avg: number | null;
  /** The open bottle with the lowest level, for the overview; else null. */
  open_bottle: { id: number; size_ml: number; level_ml: number; opened_at: string } | null;
}

export type BottleState = "sealed" | "open" | "finished";
export interface Bottle {
  id: number;
  whisky_id: number;
  size_ml: number;
  level_ml: number;
  /** Paid for this bottle, CHF. */
  price: number | null;
  bottle_number: string;
  keep_sealed: boolean;
  state: BottleState;
  added_at: string;
  added_by: string;
  opened_at: string | null;
  opened_by: string;
  finished_at: string | null;
  finished_by: string;
  /** Where it stands; all null = not placed. */
  shelf_id: number | null;
  shelf_position: number | null;
  shelf_name: string | null;
  cabinet_id: number | null;
  cabinet_name: string | null;
}

/** One tasting from a Bottle. */
export interface Dram {
  id: number;
  bottle_id: number;
  whisky_id: number;
  /** SQLite UTC "YYYY-MM-DD HH:MM:SS". */
  at: string;
  by_user: string;
  amount_ml: number;
  water_drops: number | null;
  /** Alcohol after adding water, % vol. */
  drunk_abv: number | null;
  rating: number | null;
  nose: string;
  palate: string;
  finish: string;
  note: string;
}
/** What can be changed after pouring. */
export interface DramNotes {
  water_drops: number | null;
  drunk_abv: number | null;
  rating: number | null;
  nose: string;
  palate: string;
  finish: string;
  note: string;
}

export interface WhiskyDetail extends Whisky {
  /** Sealed and open, open first. */
  bottles: Bottle[];
  /** Of all its Bottles, newest first. */
  drams: Dram[];
}

/** What lists of Bottles and Drams show of the Whisky. */
export interface WhiskyBrief {
  distillery: string;
  bottler: string;
  name: string;
  type: WhiskyType;
  country: string;
  region: string;
  age_years: number | null;
  abv: number | null;
  smokiness: number | null;
  open_months: number | null;
  look: BottleLook | null;
  label_url: string | null;
  back_label_url: string | null;
}
export type ListedBottle = Bottle & WhiskyBrief;
export type ListedDram = Dram & WhiskyBrief;

/** Answer to anything done to a Bottle: the Bottle, the Dram it made (or null) and the Whisky now. */
export interface BottleResult {
  bottle: Bottle;
  dram: Dram | null;
  whisky: WhiskyDetail;
}
export interface BottleChange {
  size_ml: number;
  price: number | null;
  bottle_number: string;
  keep_sealed: boolean;
}

export interface Preferences {
  /** The usual pour. */
  pour_ml: number;
  /** Size of a water drop: how many make 1 ml. */
  drops_per_ml: number;
}

export interface Shelf {
  id: number;
  position: number;
  /** Optional, "" = "Shelf <position>". */
  name: string;
  capacity: number;
}
/** A cabinet or open shelf unit with its own layout and an optional climate sensor. */
export interface Cabinet {
  id: number;
  name: string;
  sort: number;
  target_temp_low: number;
  target_temp_high: number;
  /** Home Assistant entity ids, "" = no sensor. */
  humidity_entity: string;
  temperature_entity: string;
  shelves: Shelf[];
}
export interface ShelfView extends Shelf {
  bottles: ListedBottle[];
}
export interface CabinetView extends Omit<Cabinet, "shelves"> {
  /** Position 1 (top) first. */
  shelves: ShelfView[];
}
export interface Storage {
  cabinets: CabinetView[];
  not_placed: ListedBottle[];
}
/** Where to put a Bottle; null takes it out of its place. */
export interface Place {
  shelf_id: number | null;
}
export interface ShelfChange {
  id?: number;
  name: string;
  capacity: number;
}
export interface CabinetChange {
  name: string;
  target_temp_low: number;
  target_temp_high: number;
  humidity_entity: string;
  temperature_entity: string;
  /** All Shelves, top first; a missing one is deleted (refused while Bottles stand on it). */
  shelves: ShelfChange[];
}

export interface ClimateReading {
  value: number | null;
  unit: string;
  /** "unavailable" = Home Assistant or the sensor does not answer (or not a number). */
  status: "ok" | "unavailable";
}
/** Live climate of one Cabinet; null = no sensor linked. */
export interface Climate {
  cabinet_id: number;
  humidity: ClimateReading | null;
  temperature: ClimateReading | null;
}
/** A Home Assistant sensor that can be linked. */
export interface ClimateSensor {
  entity_id: string;
  name: string;
  kind: "humidity" | "temperature";
  state: string;
  unit: string;
}

export interface BottlesIn {
  /** 1-100 */
  count: number;
  size_ml: number;
  price: number | null;
  keep_sealed: boolean;
}

export type LabelSide = "front" | "back";
export type AiStatus = "ok" | "limit" | "failed" | "unavailable";

/** A Profile with its advice for the open bottle, written during capture. */
export interface ProfileDraft {
  profile: Profile;
  open_months: number | null;
}

/** An existing Whisky a capture is the same as (distillery, bottler, name, age, batch, distilled year). */
export interface Duplicate {
  id: number;
  distillery: string;
  bottler: string;
  name: string;
  age_years: number | null;
  batch: string;
  distilled_year: number | null;
  bottle_count: number;
}
export type DuplicateKey = Pick<WhiskyFields, "distillery" | "bottler" | "name" | "age_years" | "batch" | "distilled_year">;

/** The AI's count of a cabinet photo; numbers and confidence are null unless status is "ok". */
export interface CabinetProposal {
  status: AiStatus;
  shelves: number | null;
  per_shelf: number | null;
  confidence: "high" | "medium" | "low" | null;
  detail: string;
}

/** The AI's reading of a bottle's photos (drafts until saved), with profile. */
export interface LabelReading {
  status: AiStatus;
  fields: Partial<WhiskyFields>;
  profile: ProfileDraft | null;
  duplicate: Duplicate | null;
  detail: string;
}

export type CaptureStatus = "pending" | "reading" | "ready" | "failed" | "limit" | "unavailable";
export interface Capture {
  id: number;
  status: CaptureStatus;
  count: number;
  size_ml: number;
  created_at: string;
  label_url: string;
  back_label_url: string | null;
  fields: Partial<WhiskyFields>;
  profile: ProfileDraft | null;
  detail: string;
  duplicate: Duplicate | null;
}

export interface FillResult {
  status: AiStatus;
  filled: string[];
  whisky: WhiskyDetail;
  detail: string;
}

export type AiProvider = "ha" | "anthropic";

export interface AiSettings {
  /** Off: no AI call at all. */
  enabled: boolean;
  provider: AiProvider;
  anthropic_model: string;
  /** e.g. "sk-ant-…1234"; the key itself never comes back from the app. */
  anthropic_key_hint: string | null;
  calls_today: number;
  daily_limit: number;
}

export interface AiSettingsChange {
  enabled: boolean;
  provider: AiProvider;
  anthropic_model: string;
  /** Only when the user typed a new key; otherwise the stored key is kept. */
  anthropic_api_key?: string;
}

export class ApiError extends Error {
  /** `detail` is the app's reason, e.g. "shelf_full" (see locales: error.*). */
  constructor(
    public status: number,
    public detail: string = "",
  ) {
    super(`HTTP ${status}`);
  }
}

async function errorDetail(response: Response): Promise<string> {
  try {
    const body = await response.json();
    return typeof body?.detail === "string" ? body.detail : "";
  } catch {
    return "";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const json = typeof init.body === "string";
  const response = await fetch(path, {
    ...init,
    headers: init.headers ?? (json ? { "Content-Type": "application/json" } : undefined),
  });
  if (!response.ok) throw new ApiError(response.status, await errorDetail(response));
  return response.status === 204 ? (undefined as T) : response.json();
}

export interface StockRow extends Pick<WhiskyBrief, "distillery" | "bottler" | "name" | "type" | "country" | "region" | "smokiness"> {
  whisky_id: number;
  /** Bottles in the cellar, and how many of them are open. */
  count: number;
  open_count: number;
  /** What is left in them. */
  level_ml: number;
  /** CHF, sum over the Bottles: price paid, else the middle of the AI's estimate; open ones count by their level. null = nothing known. */
  value: number | null;
  /** Of the count, Bottles whose value is an estimate / unknown. */
  estimated: number;
  unknown: number;
}
export interface MonthRow {
  month: string; // "YYYY-MM"
  type: WhiskyType;
  country: string;
  added: number;
  finished: number;
  poured_ml: number;
}
export interface Stats {
  stock: StockRow[];
  timeline: MonthRow[];
}

export type Serve = "any" | "neat" | "cocktail";
export interface PairingPlace {
  shelf_id: number;
  shelf_position: number;
  shelf_name: string;
  cabinet: string;
  count: number;
}
export interface PairingPick extends WhiskyBrief {
  whisky_id: number;
  taste: string;
  why: string;
  rule: string;
  /** How to serve it: neat, how much water, or a cocktail. */
  serving: string;
  /** Without the ones to keep sealed. */
  bottle_count: number;
  open_bottle: Whisky["open_bottle"];
  places: PairingPlace[];
  not_placed: number;
}
/** "empty" = no Bottle to offer (no AI call); the rest as for other AI calls. */
export type PairingStatus = AiStatus | "empty";
export interface PairingAnswer {
  status: PairingStatus;
  picks: PairingPick[];
  detail: string;
  id: number | null;
}
export interface PairingEntry {
  id: number;
  asked_at: string;
  asked_by: string;
  question: string;
  cigar: string;
  serve: Serve;
}
export interface SavedPairing extends PairingEntry {
  picks: PairingPick[];
}

/** What a checked backup contains; nothing is changed yet. */
export interface RestoreSummary {
  created: string;
  version: string;
  whiskies: number;
  bottles: number;
  photos: number;
}
export interface RestoreResult {
  whiskies: number;
  bottles: number;
  photos: number;
  /** The safety copy of the state before, in /data/restore-safety. */
  safety: string;
}

const send = <T>(method: string, path: string, body?: unknown) =>
  request<T>(path, { method, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });

export const api = {
  health: () => request<{ status: string; version: string }>("api/health"),
  me: () => request<{ is_admin: boolean }>("api/me"),
  changelog: async () => (await request<{ markdown: string }>("api/changelog")).markdown,
  getAiSettings: () => request<AiSettings>("api/ai-settings"),
  aiStatus: () => request<{ enabled: boolean }>("api/ai-status"),
  saveAiSettings: (change: AiSettingsChange) => send<AiSettings>("PUT", "api/ai-settings", change),
  testAi: () => send<{ status: AiStatus; detail: string }>("POST", "api/ai-settings/test"),
  systemCheck: async () => (await send<{ checks: Check[] }>("POST", "api/system-check")).checks,
  restoreCheck: (zip: Blob) =>
    request<RestoreSummary>("api/restore/check", { method: "POST", body: zip, headers: { "Content-Type": "application/zip" } }),
  restoreApply: () => send<RestoreResult>("POST", "api/restore/apply"),
  restoreCancel: () => send<void>("DELETE", "api/restore/pending"),
  getPreferences: () => request<Preferences>("api/preferences"),
  savePreferences: (p: Preferences) => send<Preferences>("PUT", "api/preferences", p),

  // Whiskies
  /** Whiskies with Bottles in the cellar. */
  listWhiskies: (q = "", type: WhiskyType | null = null) => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (type) params.set("type", type);
    return request<Whisky[]>(`api/whiskies?${params}`);
  },
  getWhisky: (id: number) => request<WhiskyDetail>(`api/whiskies/${id}`),
  createWhisky: (
    whisky: WhiskyFields,
    bottles: BottlesIn,
    drafts: { front: string | null; back: string | null },
    lang: string,
    profile: ProfileDraft | null = null,
  ) =>
    send<WhiskyDetail>("POST", `api/whiskies?lang=${lang}`, {
      ...whisky,
      bottles,
      draft_label: drafts.front,
      draft_back_label: drafts.back,
      profile,
    }),
  updateWhisky: (id: number, whisky: WhiskyFields) => send<WhiskyDetail>("PUT", `api/whiskies/${id}`, whisky),
  deleteWhisky: (id: number) => send<void>("DELETE", `api/whiskies/${id}`),
  findDuplicate: (key: DuplicateKey) => send<Duplicate | null>("POST", "api/whiskies/duplicate", key),
  addBottles: (id: number, bottles: BottlesIn) => send<WhiskyDetail>("POST", `api/whiskies/${id}/bottles`, bottles),
  requestProfile: (id: number, lang: string) => send<WhiskyDetail>("POST", `api/whiskies/${id}/profile?lang=${lang}`),
  /** One AI call in the background: build the 3D look from the photos (look_status "pending"; poll getWhisky). 409 no_photo without a front photo. */
  requestLook: (id: number) => send<WhiskyDetail>("POST", `api/whiskies/${id}/look`),
  /** Use a product picture: 422 no_product_picture when it does not show one bottle alone. */
  useProductLink: (id: number, url: string) => send<WhiskyDetail>("POST", `api/whiskies/${id}/product-link`, { url }),
  /** 8 to 12 photos taken while turning the bottle, as drafts, the front first. */
  usePhotosAround: (id: number, drafts: string[]) => send<WhiskyDetail>("POST", `api/whiskies/${id}/photos-around`, { drafts }),
  useProductPicture: (id: number, file: Blob) =>
    request<WhiskyDetail>(`api/whiskies/${id}/product-picture`, { method: "POST", body: file, headers: { "Content-Type": "application/octet-stream" } }),
  /** Set by hand; null = back to the default for its type. */
  saveLook: (id: number, look: BottleLook | null) => send<WhiskyDetail>("PUT", `api/whiskies/${id}/look`, { look }),

  // Bottles and Drams
  /** Open Bottles, longest open first. */
  listOpen: () => request<ListedBottle[]>("api/bottles/open"),
  /** Newest first. */
  listFinished: () => request<ListedBottle[]>("api/bottles/finished"),
  updateBottle: (id: number, change: BottleChange) => send<BottleResult>("PUT", `api/bottles/${id}`, change),
  /** Open without pouring. 409 keep_sealed when marked so. */
  openBottle: (id: number) => send<BottleResult>("POST", `api/bottles/${id}/open`),
  /** Undo opening: only while full and without Drams. */
  resealBottle: (id: number) => send<BottleResult>("POST", `api/bottles/${id}/reseal`),
  /** Pour a Dram: opens a sealed Bottle, takes at most what is left. amount_ml 0 = only taste notes. */
  pour: (id: number, amount_ml: number, notes: Partial<DramNotes> = {}) =>
    send<BottleResult>("POST", `api/bottles/${id}/drams`, { amount_ml, ...notes }),
  /** Correct the level by hand (open Bottles). */
  setLevel: (id: number, level_ml: number) => send<BottleResult>("PUT", `api/bottles/${id}/level`, { level_ml }),
  finishBottle: (id: number) => send<BottleResult>("POST", `api/bottles/${id}/finish`),
  /** Undo finishing: open again, with its old level, at its old place if there is room. */
  unfinishBottle: (id: number) => send<BottleResult>("POST", `api/bottles/${id}/unfinish`),
  deleteBottle: (id: number) => send<void>("DELETE", `api/bottles/${id}`),
  /** Newest first. */
  listDrams: () => request<ListedDram[]>("api/drams"),
  updateDram: (id: number, notes: DramNotes) => send<Dram>("PUT", `api/drams/${id}`, notes),
  /** Delete a Dram; refund = pour it back into the Bottle (undo). */
  deleteDram: (id: number, refund: boolean) => send<BottleResult>("DELETE", `api/drams/${id}?refund=${refund}`),

  // Storage: layout (admins only) and where bottles stand
  getStorage: () => request<Storage>("api/storage"),
  placeBottle: (id: number, place: Place) => send<Storage>("PUT", `api/bottles/${id}/location`, place),
  createCabinet: (cabinet: CabinetChange) => send<Cabinet>("POST", "api/cabinets", cabinet),
  updateCabinet: (id: number, cabinet: CabinetChange) => send<Cabinet>("PUT", `api/cabinets/${id}`, cabinet),
  deleteCabinet: (id: number) => send<void>("DELETE", `api/cabinets/${id}`),
  orderCabinets: (ids: number[]) => send<Storage>("PUT", "api/cabinets/order", { ids }),
  cabinetFromPhoto: (draft: string) => send<CabinetProposal>("POST", "api/cabinets/from-photo", { draft }),
  getClimate: () => request<Climate[]>("api/climate"),
  listClimateSensors: () => request<ClimateSensor[]>("api/climate/sensors"),

  // Statistics and suggestions
  getStats: () => request<Stats>("api/stats"),
  /** At least one of question, cigar, or a serve other than "any" (else 422). */
  pair: (ask: { question: string; cigar: string; serve: Serve }, lang: string) =>
    send<PairingAnswer>("POST", "api/pairing", { ...ask, lang }),
  pairingHistory: () => request<PairingEntry[]>("api/pairings"),
  savedPairing: (id: number) => request<SavedPairing>(`api/pairings/${id}`),
  deletePairing: (id: number) => send<void>("DELETE", `api/pairings/${id}`),

  // Capture
  uploadDraft: async (jpeg: Blob) =>
    (
      await request<{ draft: string }>("api/labels/drafts", {
        method: "POST",
        body: jpeg,
        headers: { "Content-Type": "image/jpeg" },
      })
    ).draft,
  /** One AI call reading all photos of the bottle (front first). */
  readLabels: (drafts: string[], lang: string) => send<LabelReading>("POST", `api/labels/read?lang=${lang}`, { drafts }),
  fillFromLabel: (id: number, lang: string) => send<FillResult>("POST", `api/whiskies/${id}/label/read?lang=${lang}`),
  uploadLabel: (id: number, jpeg: Blob, side: LabelSide = "front") =>
    request<WhiskyDetail>(`api/whiskies/${id}/label?side=${side}`, {
      method: "PUT",
      body: jpeg,
      headers: { "Content-Type": "image/jpeg" },
    }),
  createCapture: (front: string, back: string | null, count: number, size_ml: number, lang: string) =>
    send<Capture>("POST", `api/captures?lang=${lang}`, { front, back, count, size_ml }),
  listCaptures: () => request<Capture[]>("api/captures"),
  getCapture: (id: number) => request<Capture>(`api/captures/${id}`),
  retryAllCaptures: () => send<Capture[]>("POST", "api/captures/retry-all"),
  retryCapture: (id: number) => send<Capture>("POST", `api/captures/${id}/retry`),
  saveCapture: (id: number, whisky: WhiskyFields, bottles: BottlesIn) =>
    send<WhiskyDetail>("POST", `api/captures/${id}/save`, { ...whisky, bottles }),
  addCaptureTo: (id: number, whiskyId: number, bottles: BottlesIn) =>
    send<WhiskyDetail>("POST", `api/captures/${id}/add-to/${whiskyId}`, bottles),
  deleteCapture: (id: number) => send<void>("DELETE", `api/captures/${id}`),
};
