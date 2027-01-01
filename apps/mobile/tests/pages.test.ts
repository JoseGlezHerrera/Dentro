import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";

import App from "../src/App.vue";
import type { PlaceState } from "../src/api.ts";
import { forget, known, remember } from "../src/places.ts";
import { routes } from "../src/router.ts";
import { startUpload, uploadOf } from "../src/upload.ts";

const KEY = "k".repeat(43);
const LINK = { id: "l1", token: "t".repeat(22), created_at: "2026-12-31T10:00:00Z", expires_at: null };
const base: PlaceState = { title: "La cocina", status: "ready", created_at: "2026-12-31T10:00:00Z", problem: null, links: [] };

let asked: [string, string, unknown][];
let answers: Record<string, unknown>;
let page: VueWrapper;

async function open(path: string, state: Partial<PlaceState> = {}): Promise<VueWrapper> {
  answers["GET /place"] = { ...base, ...state };
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push(path);
  page = mount(App, { global: { plugins: [router] }, attachTo: document.body });
  await flushPromises();
  return page;
}
const press = async (words: string): Promise<void> => {
  const button = page.findAll("button, a").find((b) => b.text().startsWith(words));
  if (!button) throw new Error(`there is no «${words}» in: ${page.text()}`);
  await button.trigger("click");
  await flushPromises();
};

beforeEach(() => {
  [asked, answers] = [[], {}];
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  vi.stubGlobal("fetch", async (url: string, { method, headers, body }: RequestInit) => {
    const call = `${method} ${url.replace("/api", "")}`;
    asked.push([call, (headers as Record<string, string>)["Authorization"] ?? "", body ? JSON.parse(body as string) : null]);
    const answer = answers[call];
    if (answer instanceof Response) return answer.clone();
    return answer === undefined ? new Response(null, { status: 204 }) : Response.json(answer);
  });
});
afterEach(() => {
  page.unmount();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  for (const place of [...known]) forget(place.key);
});

test("the key travels in a header and never in the address", async () => {
  await open(`/sitio#${KEY}`);
  expect(asked).toEqual([["GET /place", `Bearer ${KEY}`, null]]);
});

test.each<[string, Partial<PlaceState>, string]>([
  ["queued", { status: "queued", ahead: 2, asleep: false }, "Hay 2 vídeos antes que el tuyo."],
  ["queued", { status: "queued", ahead: 0, asleep: true }, "está apagado u ocupado"],
  ["working", { status: "working", step: "train", share: 0.5 }, "Creando el espacio en 3D"],
  ["uploading", { status: "uploading" }, "La subida se ha interrumpido"],
  ["failed", { status: "failed", problem: { code: "too_short", seconds: 6 } }, "El vídeo dura 6 segundos"],
  ["failed", { status: "failed", problem: { code: "never heard of it" } }, "Ha habido un fallo en Dentro"],
  ["ready", {}, "Entrar"],
  ["ready", { problem: { code: "lost", placed: 80, total: 100 } }, "El sitio está listo, pero podría quedar mejor. Solo se reconoció el 80 %"],
])("a place that is %s says so (%#)", async (_, state, words) => {
  expect((await open(`/sitio#${KEY}`, state)).text()).toContain(words);
});

test("keeps asking while there is something to wait for, and only while somebody looks", async () => {
  await open(`/sitio#${KEY}`, { status: "working", step: "frames", share: 0 });
  await vi.advanceTimersByTimeAsync(5000);
  expect(asked.length).toBe(2);
  const looking = vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
  await vi.advanceTimersByTimeAsync(60_000);
  expect(asked.length).toBe(2);
  looking.mockRestore();
  answers["GET /place"] = base;
  document.dispatchEvent(new Event("visibilitychange"));
  await flushPromises();
  await vi.advanceTimersByTimeAsync(60_000);
  expect(asked.length).toBe(3);
});

test("shares only after saying what will be seen, and closes only after asking", async () => {
  await open(`/sitio#${KEY}`);
  expect(page.text()).toContain("verá el interior del sitio y las caras");
  answers["POST /place/links"] = { ...LINK, expires_at: "2027-01-07T10:00:00Z" };
  await page.get("select").setValue("7");
  await press("De acuerdo, crear el enlace");
  expect(asked.at(-1)).toEqual(["POST /place/links", `Bearer ${KEY}`, { days: 7, agreed: true }]);
  expect(page.text()).toContain("Hasta el 7 de enero de 2027");
  await press("Desactivar");
  expect(asked.at(-1)![0]).toBe("POST /place/links");
  await press("Desactivar");
  expect(asked.at(-1)![0]).toBe("DELETE /place/links/l1");
  expect(page.text()).not.toContain("Enlaces activos");
});

test("deletes after asking, and forgets it", async () => {
  await open(`/sitio#${KEY}`);
  expect(known.map((place) => place.title)).toEqual(["La cocina"]);
  await press("Borrar este sitio");
  expect(asked.length).toBe(1);
  await press("Borrar para siempre");
  expect(asked.at(-1)![0]).toBe("DELETE /place");
  expect(page.text()).toContain("Ya no queda nada de este sitio");
  expect(known).toEqual([]);
});

test("an upload can be called off", async () => {
  remember(KEY, "La cocina");
  let stopped = false;
  answers["POST /place/upload"] = { bytes: 5, part_bytes: 5, missing: [{ number: 1, bytes: 5, url: "http://files/1" }] };
  vi.stubGlobal("XMLHttpRequest", class {
    upload = {};
    onabort = (): void => {};
    open(): void {}
    send(): void {}
    abort(): void {
      stopped = true;
      this.onabort();
    }
  }); // prettier-ignore
  startUpload(new File(["12345"], "a.mp4"), KEY);
  await open(`/sitio#${KEY}`);
  expect(page.text()).toContain("La cocina");
  expect(page.text()).toContain("Subiendo el vídeo");
  await press("Borrar este sitio");
  await press("Borrar para siempre");
  expect(stopped).toBe(true);
  expect(uploadOf(KEY)).toBeUndefined();
  expect(page.text()).toContain("Ya no queda nada de este sitio");
});

test("a place that is not there stays on the list until its owner says so", async () => {
  remember(KEY, "La cocina");
  answers["GET /place"] = undefined;
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push(`/sitio#${KEY}`);
  vi.stubGlobal("fetch", async () => Response.json({ error: "not_found" }, { status: 404 }));
  page = mount(App, { global: { plugins: [router] } });
  await flushPromises();
  expect(page.text()).toContain("No se encuentra este sitio");
  expect(known.length).toBe(1);
  await press("Quitarlo de mi lista");
  expect(known.length).toBe(0);
});

test("an address without a key does not even ask", async () => {
  await open("/sitio#nonsense");
  expect(asked).toEqual([]);
  expect(page.text()).toContain("No se encuentra este sitio");
});

test("an invitation can bring its code, and a refusal is explained", async () => {
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:video"); // jsdom cannot open videos
  await open("/nuevo#K7Q2-M4XZ-9RTB");
  expect(page.get<HTMLInputElement>("input[name=code]").element.value).toBe("K7Q2-M4XZ-9RTB");
  expect(page.text()).toContain("el ordenador personal de quien desarrolla Dentro");
  await page.get("input[name=title]").setValue("La cocina");
  const input = page.get<HTMLInputElement>("input[name=video]");
  Object.defineProperty(input.element, "files", { value: [new File(["x".repeat(20)], "a.mp4", { type: "video/mp4" })] });
  await input.trigger("change");
  await page.get("input[name=agreed]").setValue(true);
  answers["POST /places"] = Response.json({ error: "full_today", again_at: "2027-01-01T10:00:00Z" }, { status: 429 });
  await page.get("form").trigger("submit");
  await flushPromises();
  expect(asked.at(-1)![2]).toEqual({ code: "K7Q2-M4XZ-9RTB", title: "La cocina", bytes: 20, agreed: true });
  expect(page.text()).toContain("Hoy ya se ha alcanzado el máximo de vídeos");
});
