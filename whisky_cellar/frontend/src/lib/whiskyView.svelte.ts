// How the Whiskies tab shows its whiskies. Remembered per device; starts with the 3D scroll-through.

export type WhiskyView = "3d" | "list" | "cards" | "table";
export const WHISKY_VIEWS: WhiskyView[] = ["3d", "list", "cards", "table"];

const STORAGE_KEY = "whisky_cellar.whisky_view";

function saved(): WhiskyView {
  try {
    const value = localStorage.getItem(STORAGE_KEY) as WhiskyView | null;
    if (value && WHISKY_VIEWS.includes(value)) return value;
  } catch {
    // Private mode or blocked storage: start with the first view.
  }
  return WHISKY_VIEWS[0];
}

export const listView = $state<{ current: WhiskyView }>({ current: saved() });

export function setListView(view: WhiskyView): void {
  listView.current = view;
  try {
    localStorage.setItem(STORAGE_KEY, view);
  } catch {
    // Not remembered, but the view still changes.
  }
}
