// Small text helpers shared by the storage view, the layout editor and whiskey detail.
import { ApiError, type Bottle, type PairingPlace, type Shelf } from "./api";
import { t } from "./i18n.svelte";

/** The app's reason for a refusal ("shelf_full" ...) as a sentence, or a general error. */
export function errorText(err: unknown): string {
  if (err instanceof ApiError && err.detail) {
    const key = `error.${err.detail}`;
    const text = t(key);
    if (text !== key) return text;
  }
  return t("error.generic");
}

/** "Schrank A" for a short name like "A", else the name as it is ("Wohnzimmer"). */
export function cabinetLabel(name: string): string {
  return name.length <= 2 ? t("storage.cabinet", { name }) : name;
}

/** The Shelf's own name, else "Tablar 2". */
export function shelfLabel(shelf: Pick<Shelf, "position" | "name">): string {
  return shelf.name || t("storage.shelf", { shelf: shelf.position });
}

/** "Schrank A · Tablar 2" or "nicht platziert". */
export function placeText(where: Pick<Bottle, "cabinet_name" | "shelf_position" | "shelf_name">): string {
  if (where.cabinet_name === null || where.shelf_position === null) return t("storage.notPlaced");
  const shelf = shelfLabel({ position: where.shelf_position, name: where.shelf_name ?? "" });
  return `${cabinetLabel(where.cabinet_name)} · ${shelf}`;
}

/** The same for a place of a suggested whiskey. */
export function pairingPlaceText(place: PairingPlace): string {
  return placeText({ ...place, cabinet_name: place.cabinet });
}
