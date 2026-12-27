<script lang="ts">
  // "Schränke einrichten": create, change, order and delete Cabinets (admins only;
  // the app refuses everyone else, this page only hides the forms).
  // A new Cabinet takes a name and equal Shelves; each Shelf can then be changed on its own.
  import { api, type CabinetView, type ClimateSensor, type Storage } from "../lib/api";
  import { Action } from "../lib/action.svelte";
  import { ai } from "../lib/aiStatus.svelte";
  import { formatTemperature, moved } from "../lib/cabinet";
  import { t } from "../lib/i18n.svelte";
  import { toLabelJpeg } from "../lib/image";
  import { cabinetLabel } from "../lib/storage";

  /** A Shelf in the form; `key` keeps its row while it moves, `count` = Bottles standing on it. */
  interface ShelfDraft {
    key: number;
    id?: number;
    name: string;
    capacity: number;
    count: number;
  }

  /** The limits the app enforces too. */
  const MAX_SHELVES = 50;
  const MAX_CAPACITY = 200;
  const NEW_CABINET = { name: "", count: 3, perShelf: 8 };
  const DEFAULT_TARGET = { target_temp_low: 12, target_temp_high: 22 };

  /** A Cabinet from a photo: the AI's proposal fills the new-Cabinet form, the photo stays beside it. */
  let camera = $state<HTMLInputElement>();
  let photoUrl = $state<string | null>(null);
  let photoNote = $state("");
  let counting = $state(false);

  let storage = $state<Storage | null>(null);
  /** null = still asking Home Assistant. */
  let sensors = $state<ClimateSensor[] | null>(null);
  let status = $state<"loading" | "ready" | "forbidden" | "failed">("loading");
  const action = new Action();
  /** The Cabinet whose form is open, and the one waiting for "really delete?". */
  let editing = $state<string | null>(null);
  let deleting = $state<string | null>(null);

  let newCabinet = $state({ ...NEW_CABINET });
  let cabinetDraft = $state({ name: "", ...DEFAULT_TARGET, humidity_entity: "", temperature_entity: "" });
  let shelves = $state<ShelfDraft[]>([]);
  let nextKey = 0;

  async function load(): Promise<void> {
    try {
      const me = await api.me();
      if (!me.is_admin) {
        status = "forbidden";
        return;
      }
      storage = await api.getStorage();
      status = "ready";
    } catch {
      status = "failed";
    }
  }
  load();

  /** Asked anew each time a Cabinet is opened: a sensor may just have been paired. */
  async function loadSensors(): Promise<void> {
    sensors = null;
    try {
      sensors = await api.listClimateSensors();
    } catch {
      sensors = [];
    }
  }

  function act(work: () => Promise<unknown>): Promise<void> {
    return action.run(async () => {
      await work();
      closeForm();
      deleting = null;
      storage = await api.getStorage();
    });
  }

  function closeForm(): void {
    editing = null;
    if (photoUrl) URL.revokeObjectURL(photoUrl);
    photoUrl = null;
    photoNote = "";
  }

  function startEdit(what: string): void {
    closeForm();
    deleting = null;
    action.message = "";
    editing = what;
  }

  // Cabinets

  function addCabinet(): void {
    newCabinet = { ...NEW_CABINET };
    startEdit("cabinet-new");
  }

  function createCabinet(): void {
    const { name, count, perShelf } = newCabinet;
    act(() =>
      api.createCabinet({
        name: name.trim(),
        ...DEFAULT_TARGET,
        humidity_entity: "",
        temperature_entity: "",
        shelves: Array.from({ length: count }, () => ({ name: "", capacity: perShelf })),
      }),
    );
  }

  function editCabinet(cabinet: CabinetView): void {
    const { name, target_temp_low, target_temp_high, humidity_entity, temperature_entity } = cabinet;
    cabinetDraft = { name, target_temp_low, target_temp_high, humidity_entity, temperature_entity };
    shelves = cabinet.shelves.map((shelf) => ({
      key: nextKey++, id: shelf.id, name: shelf.name, capacity: shelf.capacity, count: shelf.bottles.length,
    }));
    startEdit(`cabinet-${cabinet.id}`);
    loadSensors();
  }

  function saveCabinet(id: number): void {
    act(() =>
      api.updateCabinet(id, {
        ...cabinetDraft,
        name: cabinetDraft.name.trim(),
        shelves: shelves.map((shelf) => ({
          ...(shelf.id === undefined ? {} : { id: shelf.id }),
          name: shelf.name.trim(),
          capacity: shelf.capacity,
        })),
      }),
    );
  }

  /** A new Shelf at the bottom, as large as the one above it. */
  function addShelf(): void {
    shelves.push({ key: nextKey++, name: "", capacity: shelves.at(-1)?.capacity ?? NEW_CABINET.perShelf, count: 0 });
  }

  function moveShelf(index: number, by: -1 | 1): void {
    [shelves[index], shelves[index + by]] = [shelves[index + by], shelves[index]];
  }

  /** The sensors of one kind; a linked one Home Assistant does not list (any more) stays selectable. */
  function sensorChoices(kind: ClimateSensor["kind"], linked: string): { id: string; label: string }[] {
    const choices = (sensors ?? [])
      .filter((sensor) => sensor.kind === kind)
      .map((sensor) => ({ id: sensor.entity_id, label: `${sensor.name} (${sensor.state} ${sensor.unit})` }));
    if (linked && !choices.some((choice) => choice.id === linked)) choices.push({ id: linked, label: linked });
    return choices;
  }

  /** Photo → one AI call → the new-Cabinet form, filled in. Any problem leaves the form for typing. */
  async function fromPhoto(): Promise<void> {
    const file = camera?.files?.[0];
    if (camera) camera.value = "";
    if (!file) return;
    addCabinet();
    photoUrl = URL.createObjectURL(file);
    counting = true;
    try {
      const proposal = await api.cabinetFromPhoto(await api.uploadDraft(await toLabelJpeg(file)));
      if (proposal.status === "ok" && proposal.shelves && proposal.per_shelf && proposal.confidence) {
        newCabinet.count = proposal.shelves;
        newCabinet.perShelf = proposal.per_shelf;
        photoNote = t("setup.photo.ok", { confidence: t(`setup.photo.confidence.${proposal.confidence}`) });
      } else {
        photoNote = t(`setup.photo.${proposal.status === "ok" ? "failed" : proposal.status}`);
      }
    } catch {
      photoNote = t("setup.photo.failed");
    } finally {
      counting = false;
    }
  }

  function cabinetSummary(cabinet: CabinetView): string {
    const count = cabinet.shelves.reduce((sum, shelf) => sum + shelf.bottles.length, 0);
    const capacity = cabinet.shelves.reduce((sum, shelf) => sum + shelf.capacity, 0);
    return [
      t("setup.shelfCount", { count: cabinet.shelves.length }),
      t("storage.fill", { count, capacity }),
      formatTemperature(cabinet.target_temp_low, cabinet.target_temp_high),
    ].join(" · ");
  }
</script>

<h2 class="page-title">{t("setup.title")}</h2>

{#snippet lineTools(what: string, first: boolean, last: boolean, order: (by: -1 | 1) => Promise<unknown>, edit: () => void, remove: () => Promise<unknown>)}
  <div class="tools">
    <button class="square" onclick={() => act(() => order(-1))} disabled={first || action.busy} aria-label={t("setup.up")}>↑</button>
    <button class="square" onclick={() => act(() => order(1))} disabled={last || action.busy} aria-label={t("setup.down")}>↓</button>
    <button onclick={edit}>{t("setup.edit")}</button>
    {#if deleting === what}
      <button class="danger" onclick={() => act(remove)} disabled={action.busy}>{t("setup.deleteYes")}</button>
    {:else}
      <button class="quiet-danger" onclick={() => ((deleting = what), (action.message = ""))}>{t("setup.delete")}</button>
    {/if}
  </div>
  {#if deleting === what && action.message}<p class="error refusal" role="alert">{action.message}</p>{/if}
{/snippet}

{#snippet formButtons(disabled: boolean)}
  {#if action.message}<p class="error full" role="alert">{action.message}</p>{/if}
  <div class="buttons">
    <button type="button" onclick={closeForm}>{t("form.cancel")}</button>
    <button class="primary" disabled={action.busy || disabled}>{t("form.save")}</button>
  </div>
{/snippet}

{#snippet newCabinetForm()}
  <form class="form" onsubmit={(e) => (e.preventDefault(), createCabinet())}>
    <label class="full">{t("setup.name")}<input bind:value={newCabinet.name} required maxlength="40" placeholder={t("setup.namePlaceholder")} /></label>
    <label>{t("setup.shelfNumber")}<input type="number" inputmode="numeric" bind:value={newCabinet.count} min="1" max={MAX_SHELVES} required disabled={counting} /></label>
    <label>{t("setup.perShelf")}<input type="number" inputmode="numeric" bind:value={newCabinet.perShelf} min="1" max={MAX_CAPACITY} required disabled={counting} /></label>
    <p class="muted hint full">{t("setup.newHint")}</p>
    {@render formButtons(counting)}
  </form>
{/snippet}

{#snippet sensorSelect(kind: ClimateSensor["kind"], field: "humidity_entity" | "temperature_entity")}
  <label class="full">
    {t(`setup.sensor.${kind}`)}
    <select bind:value={cabinetDraft[field]}>
      <option value="">{t("setup.sensor.none")}</option>
      {#each sensorChoices(kind, cabinetDraft[field]) as choice (choice.id)}<option value={choice.id}>{choice.label}</option>{/each}
    </select>
  </label>
{/snippet}

{#snippet cabinetForm(id: number)}
  <form class="form" onsubmit={(e) => (e.preventDefault(), saveCabinet(id))}>
    <label class="full">{t("setup.name")}<input bind:value={cabinetDraft.name} required maxlength="40" /></label>

    <h4 class="full">{t("setup.shelves")}</h4>
    <p class="muted hint full">{t("setup.shelvesHint")}</p>
    <ol class="shelf-list full">
      {#each shelves as shelf, i (shelf.key)}
        <li>
          <span class="number" aria-hidden="true">{i + 1}</span>
          <input
            class="shelf-name"
            bind:value={shelf.name}
            maxlength="40"
            placeholder={t("storage.shelf", { shelf: i + 1 })}
            aria-label={`${t("storage.shelf", { shelf: i + 1 })}: ${t("setup.name")}`}
          />
          <input
            class="shelf-capacity"
            type="number"
            inputmode="numeric"
            bind:value={shelf.capacity}
            min={Math.max(1, shelf.count)}
            max={MAX_CAPACITY}
            required
            aria-label={`${t("storage.shelf", { shelf: i + 1 })}: ${t("setup.capacity")}`}
          />
          <span class="shelf-tools">
            <button type="button" class="square" onclick={() => moveShelf(i, -1)} disabled={i === 0} aria-label={t("setup.shelfUp")}>↑</button>
            <button type="button" class="square" onclick={() => moveShelf(i, 1)} disabled={i === shelves.length - 1} aria-label={t("setup.shelfDown")}>↓</button>
            <button
              type="button"
              class="square quiet-danger"
              onclick={() => shelves.splice(i, 1)}
              disabled={shelf.count > 0 || shelves.length === 1}
              aria-label={t("setup.shelfRemove")}
              title={shelf.count > 0 ? t("setup.inUse", { count: shelf.count }) : t("setup.shelfRemove")}
            >✕</button>
          </span>
        </li>
      {/each}
    </ol>
    <button type="button" class="dashed full" onclick={addShelf} disabled={shelves.length >= MAX_SHELVES}>+ {t("setup.addShelf")}</button>

    <h4 class="full">{t("setup.climate")}</h4>
    <label>{t("setup.targetLow")}<input type="number" inputmode="numeric" bind:value={cabinetDraft.target_temp_low} min="-10" max={cabinetDraft.target_temp_high} required /></label>
    <label>{t("setup.targetHigh")}<input type="number" inputmode="numeric" bind:value={cabinetDraft.target_temp_high} min={cabinetDraft.target_temp_low} max="50" required /></label>
    {@render sensorSelect("temperature", "temperature_entity")}
    {@render sensorSelect("humidity", "humidity_entity")}
    <p class="muted hint full" role="status">
      {sensors === null ? t("setup.sensor.loading") : sensors.length ? t("setup.sensor.hint") : t("setup.sensor.empty")}
    </p>
    {@render formButtons(false)}
  </form>
{/snippet}

{#if status === "forbidden"}
  <p class="muted">{t("setup.forbidden")}</p>
{:else if status === "failed"}
  <p class="error" role="alert">{t("load.error")} <button class="link" onclick={load}>{t("load.retry")}</button></p>
{:else if storage}
  {@const cabinets = storage.cabinets}
  {#if action.message && editing === null && deleting === null}<p class="error" role="alert">{action.message}</p>{/if}

  <section class="card">
    <h3>{t("setup.cabinets")}</h3>
    <p class="muted hint">{t("setup.cabinetsHint")}</p>
    <ul>
      {#each cabinets as cabinet, i (cabinet.id)}
        <li>
          {#if editing === `cabinet-${cabinet.id}`}
            {@render cabinetForm(cabinet.id)}
          {:else}
            <div class="line">
              <span class="what">
                <strong>{cabinetLabel(cabinet.name)}</strong>
                <small class="muted">{cabinetSummary(cabinet)}</small>
              </span>
              {@render lineTools(
                `cabinet-${cabinet.id}`, i === 0, i === cabinets.length - 1,
                (by) => api.orderCabinets(moved(cabinets, i, by)), () => editCabinet(cabinet), () => api.deleteCabinet(cabinet.id),
              )}
            </div>
          {/if}
        </li>
      {/each}
    </ul>
    {#if editing === "cabinet-new"}
      {#if photoUrl}
        <div class="from-photo">
          <img src={photoUrl} alt={t("setup.photo.alt")} />
          <div class="proposal">
            <p class="muted" role="status">{counting ? t("setup.photo.counting") : photoNote}</p>
            {@render newCabinetForm()}
          </div>
        </div>
      {:else}
        {@render newCabinetForm()}
      {/if}
    {:else}
      <div class="add">
        <button class="dashed" onclick={addCabinet} disabled={action.busy}>+ {t("setup.addCabinet")}</button>
        {#if ai.enabled}
          <button class="dashed" onclick={() => camera?.click()} disabled={action.busy}>{t("setup.photo.button")}</button>
        {/if}
      </div>
      {#if ai.enabled}<p class="muted hint">{t("setup.photo.hint")}</p>{/if}
    {/if}
  </section>
  <!-- capture="environment" opens the rear camera directly on phones. -->
  <input bind:this={camera} type="file" accept="image/*" capture="environment" hidden onchange={fromPhoto} />

  <a class="button wide" href="#/storage">{t("setup.done")}</a>
{/if}

<style>
  .page-title { margin: 0 0 12px; font-size: 1.4rem; }
  section { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; margin-bottom: 16px; }
  h3 { margin: 0; font-size: 1.15rem; }
  h4 { margin: 8px 0 0; }
  .hint { font-size: 0.9rem; }
  ul, .shelf-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
  ul:empty { display: none; }
  ul > li { min-width: 0; padding: 10px 12px; border-radius: 12px; background: var(--bg); border: 1px solid var(--border); }
  .line { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
  .what { display: grid; flex: 1 1 180px; min-width: 0; overflow-wrap: anywhere; }
  .tools { display: flex; flex-wrap: wrap; gap: 6px; }
  .refusal { margin: 0; flex-basis: 100%; }
  .square { width: 48px; padding: 0; }
  .form { display: grid; gap: 10px; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: end; }
  .form input, select { background: var(--surface); }
  .full { grid-column: 1 / -1; }
  .buttons { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; grid-column: 1 / -1; }
  p.full { margin: 0; }
  .shelf-list li {
    display: grid; grid-template-columns: 1.6em minmax(0, 1fr) 84px auto; gap: 6px; align-items: center;
  }
  .number { color: var(--muted); text-align: right; font-variant-numeric: tabular-nums; }
  .shelf-tools { display: flex; gap: 6px; }
  /* Phone: name and size on the first line, the buttons below. */
  @media (max-width: 599px) {
    .card { padding: 16px 12px; }
    .shelf-list { gap: 14px; }
    .shelf-list li { grid-template-columns: 1.6em minmax(0, 1fr) 84px; }
    .shelf-tools { grid-column: 2 / -1; justify-content: flex-end; }
  }
  select {
    font: inherit; font-size: max(1rem, 16px); color: var(--text);
    border: 1px solid var(--border); border-radius: 12px; padding: 0 10px; min-height: 48px; width: 100%; min-width: 0;
  }
  .dashed { border-style: dashed; }
  .add { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
  .from-photo { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(min(240px, 100%), 1fr)); align-items: start; }
  .from-photo img { width: 100%; max-height: 60vh; object-fit: contain; border-radius: 12px; background: var(--bg); }
  .proposal { display: grid; gap: 10px; }
  .proposal p { margin: 0; }
</style>
