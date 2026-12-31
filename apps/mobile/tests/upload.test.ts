import { afterEach, expect, test, vi } from "vitest";

import { ApiError, type Plan } from "../src/api.ts";
import { Stale, Upload, type SendPart } from "../src/upload.ts";

const PART = 10;
const video = new File(["0123456789ABCDEFGHIJabcde"], "video.mp4", { type: "video/mp4" });

/** A storage that keeps what arrives, and an API that says what is still missing. */
class Server {
  readonly arrived = new Map<number, string>();
  round = 0;
  asked: string[] = [];
  /** What goes wrong, in order: one entry for each call to the API or each part. */
  api: (Response | Error)[] = [];
  parts: ("cut" | "stale")[] = [];

  plan(): Plan {
    this.round++;
    const sizes = [10, 10, 5];
    const missing = sizes.flatMap((bytes, i) => (this.arrived.has(i + 1) ? [] : [{ number: i + 1, bytes, url: `${i + 1}?round=${this.round}` }]));
    return { bytes: video.size, part_bytes: PART, missing };
  }
  fetch = async (url: string): Promise<Response> => {
    this.asked.push(url);
    const trouble = this.api.shift();
    if (trouble instanceof Error) throw trouble;
    if (trouble) return trouble;
    if (url.endsWith("/done")) return this.arrived.size === 3 ? Response.json({ status: "queued" }) : problem(409, "incomplete");
    return Response.json(this.plan());
  };
  send: SendPart = async (url, part, onProgress) => {
    const trouble = this.parts.shift();
    onProgress(part.size / 2);
    if (trouble === "stale") throw new Stale();
    if (trouble) throw new Error("cut");
    this.arrived.set(Number(url.split("?")[0]), await part.text());
    onProgress(part.size);
  };
  get whole(): string {
    return [1, 2, 3].map((n) => this.arrived.get(n)).join("");
  }
}
const problem = (status: number, error: string): Response => Response.json({ error }, { status });

function start(server: Server): { upload: Upload; waits: number[]; run: Promise<unknown> } {
  vi.stubGlobal("fetch", server.fetch);
  const waits: number[] = [];
  const upload = new Upload(video, "key", server.send, async (ms) => void waits.push(ms));
  return { upload, waits, run: upload.run(server.plan()) };
}
afterEach(() => vi.unstubAllGlobals());

test("sends every byte once, and in its place", async () => {
  const server = new Server();
  const { upload, run } = start(server);
  expect(await run).toEqual({ status: "queued" });
  expect(server.whole).toBe(await video.text());
  expect(upload.progress).toMatchObject({ sent: video.size, total: video.size, stuck: false });
  expect(server.asked).toEqual(["/api/place/upload/done"]);
});

test("a cut only costs the part it was on", async () => {
  const server = new Server();
  server.parts = ["cut", "cut", "cut", "cut"];
  const { waits, run } = start(server);
  await run;
  expect(server.whole).toBe(await video.text());
  expect(waits.length).toBe(4);
  expect(server.asked).toEqual(["/api/place/upload/done"]);
});

test("an address that only gives cuts is changed for a new one", async () => {
  const server = new Server();
  const { send } = server;
  server.send = async (url, ...rest) => {
    if (url === "2?round=1") throw new Error("cut");
    await send(url, ...rest);
  };
  await start(server).run;
  expect(server.whole).toBe(await video.text());
  expect(server.asked).toEqual(["/api/place/upload", "/api/place/upload/done"]);
});

test("when an address expires, asks for the parts that are missing and no others", async () => {
  const server = new Server();
  server.parts = ["stale"];
  await start(server).run;
  expect(server.whole).toBe(await video.text());
  expect(server.asked).toEqual(["/api/place/upload", "/api/place/upload/done"]);
});

test("a storage that refuses everything is not hammered", async () => {
  const server = new Server();
  server.parts = Array.from({ length: 15 }, () => "stale");
  const { waits, run } = start(server);
  await run;
  expect(server.whole).toBe(await video.text());
  expect(waits).toEqual([1000, 2000, 4000, 8000]);
});

test("goes on when the storage lost a part on the way", async () => {
  const server = new Server();
  server.api = [problem(409, "incomplete")];
  await start(server).run;
  expect(server.asked).toEqual(["/api/place/upload/done", "/api/place/upload", "/api/place/upload/done"]);
});

test("waits for the network and for a server that is down, more each time", async () => {
  const server = new Server();
  server.api = [new TypeError("no network"), new Response("<html>", { status: 502 }), new TypeError("no network")];
  const { waits, run } = start(server);
  expect(await run).toEqual({ status: "queued" });
  expect(waits).toEqual([1000, 2000, 4000]);
});

test("only the API can say no: whoever asks too much is told by the wall in front of it, and waits", async () => {
  const server = new Server();
  server.api = [Response.json({ error: { code: "429", message: "Too Many Requests" } }, { status: 429 })];
  const { waits, run } = start(server);
  expect(await run).toEqual({ status: "queued" });
  expect(waits).toEqual([1000]);
});

test("stops when the API says no, and when it is told to", async () => {
  const server = new Server();
  server.api = [problem(410, "upload_lost")];
  await expect(start(server).run).rejects.toMatchObject({ code: "upload_lost" } satisfies Partial<ApiError>);

  const stopped = new Server();
  stopped.parts = ["cut", "cut", "cut", "cut", "cut", "cut"];
  const { upload, run } = start(stopped);
  upload.stop();
  await expect(run).rejects.toMatchObject({ code: "stopped" });
});
