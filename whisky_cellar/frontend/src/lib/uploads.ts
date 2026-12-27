/** Uploads running in the background, so that a page can wait for all of them. */
export class Uploads {
  private readonly running = new Set<Promise<unknown>>();

  add(upload: Promise<unknown>): void {
    const settled: Promise<unknown> = upload.catch(() => {}).then(() => this.running.delete(settled));
    this.running.add(settled);
  }

  /** Resolves when none is running any more, including those added while waiting. */
  async finished(): Promise<void> {
    while (this.running.size) await Promise.all(this.running);
  }
}
