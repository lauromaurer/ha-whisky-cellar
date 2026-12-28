/** The backend takes photos up to 5 MB. */
const MAX_ORIGINAL = 4.8 * 1024 * 1024;

/** For measuring: the photo as the camera made it, with its notes about the lens, unless it is too large or no JPEG. */
export async function toMeasuringJpeg(file: Blob): Promise<Blob> {
  return file.type === "image/jpeg" && file.size <= MAX_ORIGINAL ? file : toLabelJpeg(file, 2000, 0.9);
}

/**
 * Shrink a photo to a JPEG of at most `maxSide` px before uploading: fast on
 * Wi-Fi, small in storage, and plenty for reading a bottle's label. Keeps the phone's
 * rotation (EXIF orientation).
 */
export async function toLabelJpeg(file: Blob, maxSide = 1280, quality = 0.85): Promise<Blob> {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return new Promise((resolve, reject) =>
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("JPEG encoding failed"))),
      "image/jpeg",
      quality,
    ),
  );
}
