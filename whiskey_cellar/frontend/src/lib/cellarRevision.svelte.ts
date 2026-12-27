// Counts the changes made from outside a page (the "Welcher Whisky?" sheet lies over every tab),
// so the page below knows when what it shows is out of date.
// A page reloads in an $effect that reads `cellar.revision`.

export const cellar = $state({ revision: 0 });

/** Something was poured, undone or finished: pages showing Bottles load again. */
export function cellarChanged(): void {
  cellar.revision += 1;
}
