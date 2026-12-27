// The "Which whiskey?" pop-up, opened from the header and, to return to an answer,
// from the storage tab's highlight bar.
export const pairingSheet = $state<{
  open: boolean;
  /** A saved answer to show when opening; null = just the question field. */
  entry: number | null;
  /** The answer "Show in cellar" came from: the highlight bar offers to go back to it. */
  returnTo: number | null;
}>({ open: false, entry: null, returnTo: null });

export function openPairing(entry: number | null = null): void {
  pairingSheet.entry = entry;
  pairingSheet.open = true;
}

export function closePairing(): void {
  pairingSheet.open = false;
}
