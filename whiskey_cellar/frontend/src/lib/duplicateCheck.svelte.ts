import { api, type Duplicate } from "./api";
import type { WhiskeyFormValues } from "./whiskeyForm";
import { toFields } from "./whiskeyForm";

/**
 * Keep `duplicate` up to date while the user corrects what identifies it:
 * asks the app (debounced) whether that whiskey is already known.
 */
export function watchDuplicate(
  getForm: () => WhiskeyFormValues,
  setDuplicate: (duplicate: Duplicate | null) => void,
): void {
  $effect(() => {
    const { distillery, bottler, name, age_years, batch, distilled_year } = toFields(getForm());
    if (!distillery) {
      setDuplicate(null);
      return;
    }
    let outdated = false; // the form has changed since, or the page is gone
    const timer = setTimeout(() => {
      api.findDuplicate({ distillery, bottler, name, age_years, batch, distilled_year }).then(
        (duplicate) => outdated || setDuplicate(duplicate),
        () => {},
      );
    }, 400);
    return () => {
      outdated = true;
      clearTimeout(timer);
    };
  });
}
