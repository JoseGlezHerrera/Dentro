/** The other side of phone.ts. Only the Android app loads it. */
import { CapacitorHttp, registerPlugin, type PluginListenerHandle } from "@capacitor/core";
import { Capture } from "dentro-capture";
import { reactive } from "vue";

import { ApiError, type PlaceState } from "./api.ts";
import { text, type Facts } from "./i18n.ts";
import type { Phone } from "./phone.ts";
import type { Sending } from "./upload.ts";

interface Progress {
  sent: number;
  total: number;
  stuck: boolean;
}
type News = { key: string } & (Progress | { place: PlaceState } | { error: string; facts: Facts });

interface PhonePlugin {
  about(): Promise<{ site: string }>;
  metered(): Promise<{ metered: boolean }>;
  tells(): Promise<{ tells: boolean }>;
  send(what: { key: string; title: string; path: string; lang: string; wifi: boolean }): Promise<void>;
  hurry(what: { key: string }): Promise<void>;
  sending(): Promise<{ uploads: ({ key: string; wifi: boolean } & Progress)[] }>;
  forget(what: { key: string; failed: boolean }): Promise<void>;
  share(what: { text: string }): Promise<void>;
  addListener(event: "upload", listener: (news: News) => void): Promise<PluginListenerHandle>;
}

export async function connect(): Promise<Phone> {
  const plugin = registerPlugin<PhonePlugin>("Phone");
  const uploads = new Map<string, { sending: Sending; end: (news: News) => void }>();

  function follow(key: string, progress: Progress, wifi: boolean): Sending {
    let end!: (news: News) => void;
    const done = new Promise<PlaceState>((resolve, reject) => {
      end = (news) => {
        if ("place" in news) resolve(news.place);
        else if ("error" in news) reject(new ApiError(news.error, news.facts));
      };
    });
    done.catch(() => {}); // whoever is looking at the place tells the person
    const sending: Sending = {
      progress: reactive({ ...progress, wifi }),
      done,
      stop: () => void plugin.forget({ key, failed: true }),
      hurry() {
        this.progress.wifi = false;
        void plugin.hurry({ key });
      },
    };
    uploads.set(key, { sending, end });
    return sending;
  }

  await plugin.addListener("upload", (news) => {
    const upload = uploads.get(news.key);
    if (!upload) return;
    if ("sent" in news) {
      const { sent, total, stuck } = news;
      Object.assign(upload.sending.progress, { sent, total, stuck, wifi: false });
    } else {
      uploads.delete(news.key);
      upload.end(news);
    }
  });
  const [{ site }, { uploads: going }] = await Promise.all([plugin.about(), plugin.sending()]);
  for (const { key, wifi, ...progress } of going) follow(key, progress, wifi && !progress.sent);

  return {
    site,
    /** Through Android and not through the page: the service does not have to open itself to other origins. */
    async fetch(url, { method, headers, body }) {
      const { status, data } = await CapacitorHttp.request({ url: site + url, method, headers, data: body ?? undefined, responseType: "text" });
      return new Response(status === 204 ? null : typeof data === "string" ? data : JSON.stringify(data), { status });
    },
    record: async (instead) => (await Capture.record({ lang: text.lang, instead: instead?.path })).recording ?? null,
    pick: async (instead) => (await Capture.pick({ instead: instead?.path })).recording ?? null,
    kept: async () => (await Capture.kept()).recording ?? null,
    discard: ({ path }) => Capture.discard({ path }),
    save: ({ path }) => Capture.save({ path }),
    metered: async () => (await plugin.metered()).metered,
    async send({ path, bytes }, key, title, wifi) {
      const sending = follow(key, { sent: 0, total: bytes, stuck: false }, wifi);
      await plugin.send({ key, title, path, lang: text.lang, wifi });
      return sending;
    },
    sendingOf: (key) => uploads.get(key)?.sending,
    tells: async () => (await plugin.tells()).tells,
    forget: (key, failed) => plugin.forget({ key, failed }),
    share: (message) => plugin.share({ text: message }),
  };
}
