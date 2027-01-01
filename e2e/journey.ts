/** node e2e/journey.ts INVITATION VIDEO SCREENSHOT_FOLDER   (e2e/run.sh and e2e/published.sh prepare everything) */
import assert from "node:assert/strict";
import { createHash, createHmac } from "node:crypto";
import { existsSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

import { Browser, type Tab } from "./browser.ts";

const [invitation, video, folder] = process.argv.slice(2) as [string, string, string];
const site = new URL(invitation).origin;
const {
  DENTRO_S3_ENDPOINT: files = `http://localhost:${process.env["FILES_PORT"]}`,
  DENTRO_S3_KEY: filesKey = "local",
  DENTRO_S3_SECRET: filesSecret = "local-secret",
  DENTRO_S3_REGION: filesRegion = "us-east-1",
} = process.env;
const jobs = join(process.env["DENTRO_DATA"]!, "jobs");
const browser = await Browser.start(folder);
const owner = await browser.phone();
const guest = await browser.phone();

const began = performance.now();
async function step(title: string, check: () => Promise<void>): Promise<void> {
  await check();
  console.log(`  ok   ${title} (${Math.round((performance.now() - began) / 1000)} s)`);
}

/** Everything the storage holds right now, asked with its own keys instead of trusting the API. */
async function stored(): Promise<string[]> {
  const now = new Date().toISOString().replace(/[-:]|\.\d+/g, "");
  const scope = `${now.slice(0, 8)}/${filesRegion}/s3/aws4_request`;
  const empty = createHash("sha256").digest("hex");
  const headers = { host: new URL(files).host, "x-amz-content-sha256": empty, "x-amz-date": now };
  const names = Object.keys(headers).join(";");
  const lines = Object.entries(headers).map(([name, value]) => `${name}:${value}\n`).join("");
  const request = ["GET", "/dentro", "list-type=2", lines, names, empty].join("\n");
  const toSign = ["AWS4-HMAC-SHA256", now, scope, createHash("sha256").update(request).digest("hex")].join("\n");
  const signing = scope.split("/").reduce<string | Buffer>((k, part) => createHmac("sha256", k).update(part).digest(), `AWS4${filesSecret}`);
  const signature = createHmac("sha256", signing).update(toSign).digest("hex");
  const { host: _, ...sent } = headers;
  const authorization = `AWS4-HMAC-SHA256 Credential=${filesKey}/${scope}, SignedHeaders=${names}, Signature=${signature}`;
  const answer = await fetch(`${files}/dentro?list-type=2`, { headers: { ...sent, authorization } });
  assert.equal(answer.status, 200);
  return [...(await answer.text()).matchAll(/<Key>([^<]+)/g)].map((match) => match[1]!).filter((name) => name !== "queue/bell");
}

/** How many parts of the video are already in the storage. */
async function arrived(owner: string): Promise<number> {
  const answer = await fetch(`${site}/api/place/upload`, { method: "POST", headers: { Authorization: `Bearer ${owner}` } });
  const { bytes, part_bytes, missing } = (await answer.json()) as { bytes: number; part_bytes: number; missing: unknown[] };
  return Math.ceil(bytes / part_bytes) - missing.length;
}

/** What the page would have put in the clipboard. */
async function copied(tab: Tab, button: string): Promise<string> {
  await tab.read("navigator.clipboard.writeText = async (text) => { window.copied = text; }");
  await tab.tap(button);
  await tab.until("window.copied");
  return tab.read("window.copied");
}

async function fill(tab: Tab, title: string, file: string): Promise<void> {
  await tab.until("document.querySelector('input[name=title]')");
  await tab.type("input[name=title]", title);
  await tab.choose("input[name=video]", file);
  await tab.tap("Lo entiendo");
}

let link = "";
let key = "";
const before = await stored();
try {
  const home = await owner.open(`${site}/?lang=es`);
  await step("the home page says what this is", async () => {
    await home.untilText("Hay sitios a los que uno quiere volver");
    await sleep(2000);
    await home.photo("1-home", true);
    assert.deepEqual(home.problems, []);
  });

  await step("a file that is not a video is turned away without troubling the worker", async () => {
    const fake = join(dirname(video), "fake.mp4");
    writeFileSync(fake, "<html>".repeat(100));
    const tab = await owner.open(invitation);
    await fill(tab, "Un engaño", fake);
    await tab.tap("Subir el vídeo");
    await tab.untilText("Ese archivo no se puede leer como vídeo");
    await tab.tap("Borrar este sitio");
    await tab.tap("Borrar para siempre");
    await tab.untilText("Ya no queda nada");
  });

  const tab = await owner.open(invitation);
  await step("the form explains where the video goes before sending it", async () => {
    await fill(tab, "El cuarto de pruebas", video);
    await tab.photo("2-form", true);
    assert.match(await tab.read("document.body.innerText"), /ordenador personal de quien desarrolla Dentro/);
  });

  let going = tab;
  await step("the upload survives a cut, and goes on after closing the page", async () => {
    await tab.allow(`${files}/*`, "PUT", 2);
    await tab.tap("Subir el vídeo");
    await tab.untilText("Sin conexión");
    key = await tab.read("location.hash.slice(1)");
    assert.equal(await arrived(key), 2);
    await tab.photo("3-cut");
    await tab.allow(`${files}/*`, "PUT", 1);
    for (let i = 0; i < 60 && (await arrived(key)) < 3; i++) await sleep(500);
    assert.equal(await arrived(key), 3, "it goes on by itself when the network is back");
    await tab.close();

    going = await owner.open(`${site}/sitio#${key}`);
    await going.untilText("La subida se ha interrumpido");
    await going.choose("input[name=video]", video);
    await going.until("/En cola|Reconstruyendo el sitio/.test(document.body.innerText)");
  });

  await step("the video becomes a place, and the original is deleted", async () => {
    await going.untilText("Reconstruyendo el sitio", 60);
    await going.photo("4-working", true);
    await going.untilText("Compartir", 240);
    const left = (await stored()).filter((name) => !before.includes(name));
    assert.equal(left.filter((name) => name.endsWith("/video")).length, 0, `the video is still there: ${left}`);
    assert.ok(left.some((name) => name.endsWith(".sog")), `there is no scene: ${left}`);
    assert.deepEqual(existsSync(jobs) ? readdirSync(jobs) : [], [], "the worker keeps nothing");
  });

  await step("the owner goes in and comes back", async () => {
    await going.tap("Entrar");
    await going.until("location.pathname === '/e/' && document.documentElement.dataset.ready === 'yes'", 60);
    assert.equal(await going.read("document.title"), "El cuarto de pruebas · Dentro");
    await going.go(`${site}/sitio#${key}`);
    await going.untilText("Compartir");
    assert.doesNotMatch(await going.read("document.body.innerText"), /Enlaces activos/, "that visit is not a shared link");
  });

  await step("the owner shares it, and somebody else walks in from another phone", async () => {
    await going.tap("De acuerdo, crear el enlace");
    await going.untilText("Enlaces activos");
    await going.photo("5-shared", true);
    link = await copied(going, "Copiar");
    assert.match(link, new RegExp(`^${site}/e/#[\\w-]{22,}$`));
    const visit = await guest.open(link);
    await visit.until("document.documentElement.dataset.ready === 'yes'", 60);
    await sleep(2500);
    await visit.photo("6-inside");
    assert.deepEqual(visit.problems, [], "nothing blocked or broken");
    assert.equal(await visit.read("localStorage.length + document.cookie.length"), 0, "it leaves nothing in the visitor's phone");
  });

  await step("closing the link shuts the door", async () => {
    await going.tap("Desactivar");
    await going.untilText("Nadie podrá volver a entrar");
    await going.tap("Desactivar");
    await going.until("!document.body.innerText.includes('Enlaces activos')");
    const visit = await guest.open(link);
    await visit.untilText("Este enlace ya no funciona");
    await visit.photo("7-closed");
  });

  await step("deleting leaves nothing", async () => {
    await going.tap("Borrar este sitio");
    await going.tap("Borrar para siempre");
    await going.untilText("Ya no queda nada de este sitio");
    assert.deepEqual(await stored(), before);
    assert.deepEqual(going.problems, []);
    const again = await owner.open(`${site}/sitio#${key}`);
    await again.untilText("No se encuentra este sitio");
  });
} catch (error) {
  console.log(`  BAD  ${(error as Error).message}`);
  process.exitCode = 1;
} finally {
  await browser.close();
}
