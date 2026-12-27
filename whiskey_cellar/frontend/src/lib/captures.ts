import type { Capture } from "./api";

/** True while the AI has not finished with this pending capture yet. */
export function stillReading(capture: Capture): boolean {
  return capture.status === "pending" || capture.status === "reading";
}
