// What quick capture sends in the background. Kept outside the page, so that photos which could
// not be sent are still there after a look at another page.
import { api, type BottlesIn } from "./api";
import { i18n } from "./i18n.svelte";
import { Uploads } from "./uploads";

export interface Photo {
  url: string; // preview of the original photo, shown at once
  jpeg: Promise<Blob>; // shrunk for upload
}

export interface Entry {
  front: Photo;
  back: Photo | null;
  bottles: BottlesIn;
}

/** `unsent`: uploads that failed, kept for "send again". */
export const queue = $state<{ sent: number; unsent: Entry[] }>({ sent: 0, unsent: [] });
export const uploads = new Uploads();

async function upload(entry: Entry): Promise<void> {
  try {
    const front = await api.uploadDraft(await entry.front.jpeg);
    const back = entry.back ? await api.uploadDraft(await entry.back.jpeg) : null;
    await api.createCapture(front, back, entry.bottles.count, entry.bottles.size_ml, i18n.lang);
  } catch {
    queue.unsent.push(entry);
    return;
  }
  queue.sent += 1;
  for (const photo of [entry.front, entry.back]) if (photo) URL.revokeObjectURL(photo.url);
}

/** Upload one entry and hand it to the background reading. */
export function send(entry: Entry): void {
  uploads.add(upload(entry));
}

export function sendAgain(): void {
  for (const entry of queue.unsent.splice(0)) send(entry);
}
