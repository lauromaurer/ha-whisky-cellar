// How the Whiskeys tab shows its whiskeys. Remembered per device; starts with the 3D scroll-through.

export type WhiskeyView = "3d" | "list" | "cards" | "table";
export const WHISKEY_VIEWS: WhiskeyView[] = ["3d", "list", "cards", "table"];

const STORAGE_KEY = "whiskey_cellar.whiskey_view";

function saved(): WhiskeyView {
  try {
    const value = localStorage.getItem(STORAGE_KEY) as WhiskeyView | null;
    if (value && WHISKEY_VIEWS.includes(value)) return value;
  } catch {
    // Private mode or blocked storage: start with the first view.
  }
  return WHISKEY_VIEWS[0];
}

export const listView = $state<{ current: WhiskeyView }>({ current: saved() });

export function setListView(view: WhiskeyView): void {
  listView.current = view;
  try {
    localStorage.setItem(STORAGE_KEY, view);
  } catch {
    // Not remembered, but the view still changes.
  }
}
