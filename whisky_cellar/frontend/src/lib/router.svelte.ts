// Hash routing (#/whisky/5): works inside Home Assistant's Ingress iframe,
// and the browser back button / iPad back swipe behaves as expected.

export type Route =
  | { name: "whiskies" }
  | { name: "storage"; whiskyId: number | null }
  | { name: "storageSetup" }
  | { name: "open" }
  | { name: "tastings" }
  | { name: "stats" }
  | { name: "add" }
  | { name: "whisky"; whiskyId: number }
  | { name: "edit"; whiskyId: number }
  | { name: "settings"; tab: SettingsTab }
  | { name: "quick" }
  | { name: "captures" }
  | { name: "capture"; id: number };

/** The settings page's tabs; AI and data are for admins, the others for everyone. */
export const SETTINGS_TABS = ["preferences", "ai", "data", "info"] as const;
export type SettingsTab = (typeof SETTINGS_TABS)[number];

function parse(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const id = Number(parts[1]);
  if (parts[0] === "add") return { name: "add" };
  if (parts[0] === "open") return { name: "open" };
  if (parts[0] === "tastings") return { name: "tastings" };
  if (parts[0] === "stats") return { name: "stats" };
  if (parts[0] === "storage") {
    if (parts[1] === "setup") return { name: "storageSetup" };
    // "#/storage/whisky/12": the storage tab with Whisky 12's Bottles highlighted (from a suggestion).
    const whiskyId = parts[1] === "whisky" ? Number(parts[2]) : NaN;
    return { name: "storage", whiskyId: Number.isInteger(whiskyId) ? whiskyId : null };
  }
  if (parts[0] === "settings") {
    const tab = SETTINGS_TABS.find((x) => x === parts[1]) ?? "preferences";
    return { name: "settings", tab };
  }
  if (parts[0] === "quick") return { name: "quick" };
  if (parts[0] === "captures") {
    return Number.isInteger(id) ? { name: "capture", id } : { name: "captures" };
  }
  if (parts[0] === "whisky" && Number.isInteger(id)) {
    return parts[2] === "edit" ? { name: "edit", whiskyId: id } : { name: "whisky", whiskyId: id };
  }
  return { name: "whiskies" };
}

/** The top-level areas shown as tabs. Sub-pages (whisky, capture, settings ...) have none. */
export type Tab = "whiskies" | "storage" | "open" | "tastings" | "stats";

function tabOf(route: Route): Tab | null {
  if (route.name === "storage" || route.name === "storageSetup") return "storage";
  if (route.name === "whiskies" || route.name === "open" || route.name === "tastings" || route.name === "stats") return route.name;
  return null;
}

const initial = parse(location.hash);

/** `tab` is the area the user is in; it stays set while they visit a sub-page from there. */
export const router = $state<{ route: Route; tab: Tab }>({
  route: initial,
  tab: tabOf(initial) ?? "whiskies",
});

window.addEventListener("hashchange", () => {
  router.route = parse(location.hash);
  router.tab = tabOf(router.route) ?? router.tab;
  window.scrollTo(0, 0);
});

export function go(path: string): void {
  location.hash = path;
}
