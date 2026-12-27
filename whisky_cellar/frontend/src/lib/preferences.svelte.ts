// The household's usual pour and drop size, loaded once and shared by everything that pours.
import { api, type Preferences } from "./api";

export const preferences = $state<Preferences>({ pour_ml: 40, drops_per_ml: 20 });

export function setPreferences(saved: Preferences): void {
  Object.assign(preferences, saved);
}

export async function refreshPreferences(): Promise<void> {
  try {
    setPreferences(await api.getPreferences());
  } catch {
    // Not reachable: the usual values still work.
  }
}
