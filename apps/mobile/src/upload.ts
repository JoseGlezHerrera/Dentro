/** Sends a video in parts, straight to the storage. A cut only costs the part it was on. */
import { reactive } from "vue";

import { ApiError, ask, type PlaceState, type Plan } from "./api.ts";
import { phone } from "./phone.ts";

/** A video on its way, whether this page sends it or the Android app does. */
export interface Sending {
  readonly progress: { sent: number; total: number; stuck: boolean; wifi?: boolean };
  /** What the place looks like once everything has arrived. */
  readonly done: Promise<PlaceState>;
  stop(): void;
  /** Not to wait for a wifi any longer. Only the app waits for one. */
  hurry?(): void;
}

const TOGETHER = 3;
const WAITS = [1000, 2000, 4000, 8000, 15_000];
/** Some storages turn down an expired address in a way that browsers show as a cut. After these, a new one is asked for. */
const TRIES = 4;

/** The storage said no to a part. A fresh address usually solves it. */
export class Stale extends Error {}

export type SendPart = (url: string, part: Blob, onProgress: (sent: number) => void, stop: AbortSignal) => Promise<void>;

/** `fetch` cannot tell how much has gone out yet, so this uses the older way. */
const sendPart: SendPart = (url, part, onProgress, stop) =>
  new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("PUT", url);
    request.upload.onprogress = (event) => onProgress(event.loaded);
    request.onload = () => (request.status < 300 ? resolve() : reject(request.status < 500 ? new Stale() : new Error()));
    request.onerror = request.onabort = () => reject(new Error());
    stop.addEventListener("abort", () => request.abort());
    request.send(part);
  });

const sleep = (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));
/** Waits its turn, or until the network is back, whichever comes first. */
const pause = (ms: number): Promise<void> =>
  Promise.race([sleep(ms), new Promise<void>((resolve) => addEventListener("online", () => resolve(), { once: true }))]);

export class Upload implements Sending {
  readonly progress = reactive({ sent: 0, total: 0, stuck: false });
  done!: Promise<PlaceState>;
  private readonly stopping = new AbortController();
  private readonly stopped = new Promise<void>((resolve) => this.stopping.signal.addEventListener("abort", () => resolve()));
  private readonly file: File;
  private readonly key: string;
  private readonly send: SendPart;
  private readonly wait: (ms: number) => Promise<void>;
  private readonly going = new Map<number, number>();

  constructor(file: File, key: string, send: SendPart = sendPart, wait = pause) {
    [this.file, this.key, this.send, this.wait] = [file, key, send, wait];
    this.progress.total = file.size;
  }

  stop(): void {
    this.stopping.abort();
  }

  /** Goes on until the whole video is there, however many cuts there are. Fails only if the API says no. */
  async run(first?: Plan): Promise<PlaceState> {
    let plan = first;
    for (let fruitless = 0; ; ) {
      plan ??= await this.persist(() => ask<Plan>("POST", "/place/upload", this.key));
      const { refused, accepted } = await this.sendAll(plan);
      plan = undefined;
      if (refused) {
        fruitless = accepted ? 0 : fruitless + 1;
        if (fruitless > 1) await this.rest(fruitless - 2); // new addresses are not helping: do not insist in a hurry
        continue;
      }
      try {
        return await this.persist(() => ask<PlaceState>("POST", "/place/upload/done", this.key));
      } catch (error) {
        if (!(error instanceof ApiError && error.code === "incomplete")) throw error;
      }
    }
  }

  private async sendAll(plan: Plan): Promise<{ refused: boolean; accepted: number }> {
    const left = [...plan.missing];
    let [refused, accepted] = [false, 0];
    let arrived = plan.bytes - left.reduce((sum, part) => sum + part.bytes, 0);
    this.going.clear();
    const count = (): void => {
      this.progress.sent = arrived + [...this.going.values()].reduce((a, b) => a + b, 0);
    };
    count();
    const sender = async (): Promise<void> => {
      for (let part = left.shift(); part; part = left.shift()) {
        const { number, bytes, url } = part;
        const start = (number - 1) * plan.part_bytes;
        const piece = this.file.slice(start, start + bytes);
        try {
          await this.persist(() =>
            this.send(
              url,
              piece,
              (sent) => {
                this.going.set(number, sent);
                this.progress.stuck = false;
                count();
              },
              this.stopping.signal,
            ),
            TRIES,
          );
          arrived += bytes;
          accepted++;
        } catch (error) {
          if (!(error instanceof Stale)) throw error;
          refused = true;
          left.length = 0; // the next round asks which parts are still missing
        }
        this.going.delete(number);
        count();
      }
    };
    await Promise.all(Array.from({ length: TOGETHER }, sender));
    return { refused, accepted };
  }

  private async rest(tries: number): Promise<void> {
    this.progress.stuck = true;
    await Promise.race([this.wait(WAITS[Math.min(tries, WAITS.length - 1)]!), this.stopped]);
  }

  private async persist<T>(attempt: () => Promise<T>, tries = Infinity): Promise<T> {
    for (let failed = 0; ; failed++) {
      if (this.stopping.signal.aborted) throw new ApiError("stopped");
      try {
        const result = await attempt();
        this.progress.stuck = false;
        return result;
      } catch (error) {
        if (error instanceof Stale || (error instanceof ApiError && error.code !== "offline" && error.code !== "strange")) throw error;
        if (failed + 1 >= tries) throw new Stale();
        await this.rest(failed);
      }
    }
  }
}

/** Uploads going on in this tab, by the key of their place. They survive moving between pages. The app has its own. */
const active = new Map<string, Upload>();

export const uploadOf = (key: string): Sending | undefined => (phone ? phone.sendingOf(key) : active.get(key));

export function startUpload(file: File, key: string, plan?: Plan): Upload {
  const upload = new Upload(file, key);
  active.set(key, upload);
  const awake = keepAwake();
  const warn = (event: BeforeUnloadEvent): void => event.preventDefault();
  addEventListener("beforeunload", warn);
  upload.done = upload.run(plan).finally(() => {
    active.delete(key);
    removeEventListener("beforeunload", warn);
    awake();
  });
  upload.done.catch(() => {}); // whoever is looking at the place tells the person
  return upload;
}

/** A phone that goes to sleep stops the upload. */
function keepAwake(): () => void {
  let lock: WakeLockSentinel | null = null;
  const hold = async (): Promise<void> => {
    if (document.visibilityState !== "visible") return;
    lock = (await navigator.wakeLock?.request("screen").catch(() => null)) ?? null;
  };
  void hold();
  document.addEventListener("visibilitychange", hold);
  return () => {
    document.removeEventListener("visibilitychange", hold);
    void lock?.release();
  };
}
