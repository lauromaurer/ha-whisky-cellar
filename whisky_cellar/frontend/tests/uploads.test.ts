import assert from "node:assert/strict";
import { test } from "node:test";
import { Uploads } from "../src/lib/uploads.ts";

test("finished only when every upload is, also the earlier ones and those added while waiting", async () => {
  const uploads = new Uploads();
  const log: string[] = [];
  const later = (name: string, ms: number) => new Promise<void>((done) => setTimeout(() => (log.push(name), done()), ms));
  uploads.add(later("first", 30));
  uploads.add(later("second", 5));
  setTimeout(() => uploads.add(later("added", 40)), 10);
  await uploads.finished();
  assert.deepEqual(log, ["second", "first", "added"]);
});

test("a failed upload does not stop the waiting for the others", async () => {
  const uploads = new Uploads();
  let sent = false;
  uploads.add(Promise.reject(new Error("offline")));
  uploads.add(new Promise<void>((done) => setTimeout(() => ((sent = true), done()), 10)));
  await uploads.finished();
  assert.equal(sent, true);
});

test("nothing to wait for", async () => {
  await new Uploads().finished();
});
