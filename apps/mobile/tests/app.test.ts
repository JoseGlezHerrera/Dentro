/** The pages as they are inside the Android app: it records, sends and shares by itself. */
import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, expect, test } from "vitest";
import { reactive } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";

import App from "../src/App.vue";
import { ApiError, type PlaceState } from "../src/api.ts";
import { pretend, type Phone, type Recording } from "../src/phone.ts";
import { forget, known, remember } from "../src/places.ts";
import { routes } from "../src/router.ts";
import type { Sending } from "../src/upload.ts";

const KEY = "k".repeat(43);
const LINK = { id: "l1", token: "t".repeat(22), created_at: "2026-12-31T10:00:00Z", expires_at: null };
const base: PlaceState = { title: "La cocina", status: "ready", created_at: "2026-12-31T10:00:00Z", problem: null, links: [] };
const VIDEO: Recording = { path: "/recordings/1.mp4", at: 0, seconds: 95, bytes: 240_000_000, width: 1080, height: 1920, picked: false };

let page: VueWrapper;
let asked: string[];
let answers: Record<string, unknown>;
/** What the phone was told to do. */
let told: unknown[][];
let going: Sending & { end: (state: PlaceState | Error) => void };
let phone: Phone;

beforeEach(() => {
  [asked, answers, told] = [[], { "POST /places": { key: KEY, upload: {} } }, []];
  let end!: (state: PlaceState | Error) => void;
  const done = new Promise<PlaceState>((resolve, reject) => (end = (now) => (now instanceof Error ? reject(now) : resolve(now))));
  going = {
    progress: reactive({ sent: 0, total: VIDEO.bytes, stuck: false, wifi: false }), done, end,
    stop: () => void told.push(["stop"]), hurry: () => void told.push(["hurry"]),
  }; // prettier-ignore
  let sending: Sending | undefined;
  phone = {
    site: "https://dentro.example",
    async fetch(url, { method }) {
      const call = `${method} ${url.replace("/api", "")}`;
      asked.push(call);
      return answers[call] === undefined ? new Response(null, { status: 204 }) : Response.json(answers[call]);
    },
    record: async () => VIDEO, pick: async () => null, kept: async () => null, metered: async () => false, tells: async () => true,
    async save({ path }) { told.push(["save", path]); },
    async discard({ path }) { told.push(["discard", path]); },
    async send(...what) {
      told.push(["send", ...what]);
      return (sending = going);
    },
    sendingOf: () => sending,
    async forget(...what) { told.push(["forget", ...what]); },
    async share(text) { told.push(["share", text]); },
  }; // prettier-ignore
  pretend(phone);
});
afterEach(() => {
  page.unmount();
  pretend(undefined);
  for (const place of [...known]) forget(place.key);
});

async function open(path: string): Promise<void> {
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push(path);
  page = mount(App, { global: { plugins: [router] }, attachTo: document.body });
  await flushPromises();
}
const button = (words: string) => page.findAll("button").find((b) => b.text().startsWith(words));
async function press(words: string): Promise<void> {
  if (!button(words)) throw new Error(`there is no «${words}» in: ${page.text()}`);
  await button(words)!.trigger("click");
  await flushPromises();
}
async function fill(): Promise<void> {
  await page.get("input[name=title]").setValue(" La cocina ");
  await page.get("input[name=code]").setValue("K7Q2-M4XZ-9RTB");
  await page.get("input[name=agreed]").setValue(true);
}
async function submit(): Promise<void> {
  await page.get("form").trigger("submit");
  await flushPromises();
}

test("records, sends and says that the app can be closed", async () => {
  await open("/nuevo");
  expect(page.find("input[type=file]").exists()).toBe(false);
  expect(button("Subir el vídeo")!.attributes("disabled")).toBeDefined();
  await press("Grabar el sitio");
  expect(page.text()).toContain("Vídeo de 1:35, 240 MB");
  await fill();
  await submit();
  expect(asked).toEqual(["POST /places"]);
  expect(told).toEqual([["send", VIDEO, KEY, "La cocina", false]]);
  expect(page.text()).toContain("El vídeo se subirá aunque salgas de la app. El móvil te avisará cuando el sitio esté listo.");
  going.progress.sent = 60_000_000;
  await flushPromises();
  expect(page.text()).toContain("60 de 240 MB");
  answers["GET /place"] = { ...base, status: "queued", ahead: 0, asleep: false };
  going.end(answers["GET /place"] as PlaceState);
  await flushPromises();
  expect(page.text()).toContain("Tu vídeo es el siguiente");
});

test("does not promise a notice to who said no to the notifications", async () => {
  phone.tells = async () => false;
  answers["GET /place"] = { ...base, status: "working", step: "train", share: 0.5 };
  await open(`/sitio#${KEY}`);
  expect(page.text()).not.toContain("El móvil te avisará");
  expect(page.text()).toContain("permite las notificaciones de Dentro en los ajustes");
  phone.tells = async () => true; // they come back from the settings
  document.dispatchEvent(new Event("visibilitychange"));
  await flushPromises();
  expect(page.text()).toContain("Puedes salir de la app. El móvil te avisará cuando el sitio esté listo.");
});

test("asks before spending their mobile data, and can wait for a wifi", async () => {
  phone.metered = async () => true;
  await open("/nuevo");
  await press("Grabar el sitio");
  await fill();
  await submit();
  expect(asked).toEqual([]);
  expect(page.text()).toContain("Subir el vídeo consumirá unos 240 MB");
  going.progress.wifi = true;
  await press("Esperar a tener wifi");
  expect(told).toEqual([["send", VIDEO, KEY, "La cocina", true]]);
  expect(page.text()).toContain("Se subirá cuando el móvil se conecte a una wifi");
  await press("Subirlo ahora");
  expect(told.at(-1)).toEqual(["hurry"]);
});

test("offers what was recorded and never sent, and says what may be wrong with it", async () => {
  phone.kept = async () => ({ ...VIDEO, doubt: "dark" });
  phone.record = async () => null;
  await open("/nuevo");
  expect(page.text()).toContain("Este vídeo está sin subir");
  expect(page.text()).toContain("Había muy poca luz");
  await press("Guardar una copia");
  expect(told).toEqual([["save", VIDEO.path]]);
  expect(page.text()).toContain("Copia guardada en la galería");
  await press("Grabar otro"); // and they come back without another one
  expect(page.text()).toContain("Vídeo de 1:35");
});

test("a new recording only takes the place of the one they have just made", async () => {
  const [old, first, second, theirs] = ["old", "first", "second", "theirs"].map((name) => ({ ...VIDEO, path: name, picked: name === "theirs" }));
  const [made, instead] = [[first!, second!], [] as (string | undefined)[]];
  phone.kept = async () => old!;
  phone.record = async (spare) => (instead.push(spare?.path), made.shift() ?? null);
  phone.pick = async (spare) => (instead.push(spare?.path), theirs!);
  await open("/nuevo");
  await press("Grabar otro"); // it could be of another place: the old one stays
  await press("Grabarlo otra vez");
  await press("Usar un vídeo"); // nobody said that the second one was no good
  await press("Usar un vídeo"); // but this was a copy, and theirs is still in the gallery
  await press("Grabarlo otra vez");
  expect(instead).toEqual([undefined, "first", undefined, "theirs", "theirs"]);
});

test("deletes a recording when they are sure, and then offers the one before", async () => {
  const waiting = [{ ...VIDEO, poster: "data:image/jpeg;base64,AAAA" }, { ...VIDEO, path: "/recordings/0.mp4", seconds: 61 }];
  phone.kept = async () => waiting[0] ?? null;
  phone.discard = async ({ path }) => void (told.push(["discard", path]), waiting.shift());
  await open("/nuevo");
  expect(page.get(".taken img").attributes("src")).toBe("data:image/jpeg;base64,AAAA");
  await press("Borrar este vídeo");
  await press("Volver");
  expect(told).toEqual([]);
  await press("Borrar este vídeo");
  await press("Borrarlo");
  expect(told).toEqual([["discard", VIDEO.path]]);
  expect(page.text()).toContain("Vídeo de 1:01");
  await press("Borrar este vídeo");
  await press("Borrarlo");
  expect(page.text()).not.toContain("Vídeo de");
  expect(button("Subir el vídeo")!.attributes("disabled")).toBeDefined();
});

test("a video that would not work is not sent, and a camera without permission is explained", async () => {
  phone.pick = async () => ({ ...VIDEO, seconds: 6 });
  phone.record = async () => Promise.reject(Object.assign(new Error(), { code: "no_camera" }));
  await open("/nuevo");
  await press("Usar un vídeo");
  expect(page.text()).toContain("El vídeo dura 6 segundos");
  expect(button("Subir el vídeo")!.attributes("disabled")).toBeDefined();
  await press("Grabarlo otra vez");
  expect(page.text()).toContain("Sin permiso para usar la cámara");
});

test("shares with the phone's own menu, with an address that works for everybody", async () => {
  answers["GET /place"] = { ...base, links: [LINK] };
  await open(`/sitio#${KEY}`);
  expect(told).toEqual([["forget", KEY, false]]); // they are looking at it: no need for a notification
  await press("Mandar");
  expect(told.at(-1)![1]).toMatch(/La cocina.* https:\/\/dentro\.example\/e\/#t{22}$/s);
});

test("a place that failed gives the recording back", async () => {
  answers["GET /place"] = { ...base, status: "failed", problem: { code: "strange" } };
  await open(`/sitio#${KEY}`);
  expect(told).toEqual([["forget", KEY, true]]);
});

test("deleting a place that was never ready does not take its recording away without a word", async () => {
  answers["GET /place"] = { ...base, status: "working", step: "train", share: 0.5 };
  phone.kept = async () => VIDEO;
  await open(`/sitio#${KEY}`);
  await press("Borrar este sitio");
  await press("Borrar para siempre");
  expect(asked).toContain("DELETE /place");
  expect(told).toEqual([["forget", KEY, true]]);
  expect(page.text()).toContain("La app aún guarda un vídeo");
  expect(page.get("a[href='/nuevo']").text()).toBe("Ver el vídeo");
});

test("deleting a place that was ready leaves nothing, whatever else is waiting", async () => {
  answers["GET /place"] = base;
  phone.kept = async () => VIDEO; // of another place
  await open(`/sitio#${KEY}`);
  await press("Borrar este sitio");
  await press("Borrar para siempre");
  expect(told).toEqual([["forget", KEY, false], ["forget", KEY, false]]); // prettier-ignore
  expect(page.text()).toContain("Ya no queda nada de este sitio");
});

test("an upload that the service turns down is explained", async () => {
  await open("/nuevo");
  await press("Grabar el sitio");
  await fill();
  await submit();
  answers["GET /place"] = { ...base, status: "uploading" };
  going.end(new ApiError("upload_lost", {}));
  await flushPromises();
  expect(page.text()).toContain("Esta subida ya no se puede continuar");
});

test("an upload that began somewhere else has to go on there", async () => {
  remember(KEY, "La cocina");
  answers["GET /place"] = { ...base, status: "uploading" };
  await open(`/sitio#${KEY}`);
  expect(page.text()).toContain("El vídeo de este sitio no está en el móvil");
  expect(page.find("input[type=file]").exists()).toBe(false);
});
