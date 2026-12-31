/**
 * Uses the page like a visitor would, with the scenes that `dentro serve` offers.
 *
 *   BROWSER="chromium" node tests/page.check.ts http://127.0.0.1:8000 SCREENSHOT_FOLDER
 */
import assert from "node:assert/strict";
import { setTimeout as sleep } from "node:timers/promises";

import { Browser, type Tab } from "../../../e2e/browser.ts";

const [base = "http://127.0.0.1:8000", folder = "screenshots"] = process.argv.slice(2);
const browser = await Browser.start(folder);
const phone = await browser.phone();
const open = (path: string): Promise<Tab> => phone.open(`${base}/${path}`);

async function cover(): Promise<void> {
  for (const [lang, words] of [["es", "Elijan un sitio"], ["en", "Choose a place"]] as const) {
    const tab = await open(`?lang=${lang}`);
    await tab.until("document.querySelectorAll('#places a').length > 0");
    assert.equal(await tab.read("document.getElementById('status').textContent"), words);
    assert.equal(await tab.read("document.documentElement.lang"), lang);
    if (lang === "es") await tab.photo("cover");
    assert.deepEqual(tab.problems, []);
  }
}

async function visit(scene: string): Promise<void> {
  const tab = await open(`?lang=es&scene=${scene}&format=spz&splats=10000&dpr=1`);
  await tab.until("document.documentElement.dataset.ready === 'yes'");
  const touring = "document.getElementById('tour').getAttribute('aria-pressed') === 'true'";
  assert.equal(await tab.read(touring), true, "the tour starts by itself");
  const credits = await tab.read<string[]>("[...document.querySelectorAll('#credits a')].map((a) => `${a.textContent} ${a.href}`)");
  assert.deepEqual(credits, ["Somebody https://example.org/room", "CC BY 4.0 https://example.org/licence"]);
  await sleep(2500);
  await tab.photo("tour");

  await tab.touch("touchStart", [{ x: 300, y: 400 }]);
  for (let x = 290; x >= 100; x -= 10) await tab.touch("touchMove", [{ x, y: 400 }]);
  await tab.touch("touchEnd", []);
  assert.equal(await tab.read(touring), false, "touching the view stops the tour");
  const looked = await tab.rest("looked");

  const box = await tab.read<{ x: number; y: number; width: number; height: number }>("document.getElementById('walk').getBoundingClientRect().toJSON()");
  assert.ok(box.width >= 48 && box.height >= 48, "the walk button is easy to hit");
  await tab.touch("touchStart", [{ x: box.x + box.width / 2, y: box.y + box.height / 2 }]);
  await sleep(1500);
  await tab.touch("touchEnd", []);
  assert.ok(!looked.equals(await tab.rest("walked")), "holding the button walks");
  assert.deepEqual(tab.problems, []);
}

async function measure(scene: string, format: string): Promise<void> {
  const tab = await open(`?scene=${scene}&format=${format}&splats=10000&dpr=1&measure=3&device=check`);
  await tab.until("document.documentElement.dataset.measured === 'yes'");
  assert.deepEqual(tab.problems, []);
}

/** Everybody starts with the light version, and a computer that keeps up ends with the most detailed one. */
async function sharpen(scene: string): Promise<void> {
  const tab = await phone.open(`${base}/?scene=${scene}&format=sog&dpr=1&smooth=0.1`, true);
  await tab.until("document.documentElement.dataset.ready === 'yes'");
  await tab.photo("light");
  const { variants } = (await (await fetch(`${base}/scenes/${scene}/scene.json`)).json()) as { variants: { splats: number }[] };
  const most = Math.max(...variants.map((variant) => variant.splats));
  await tab.until(`document.documentElement.dataset.splats === '${most}'`, 60);
  await sleep(500);
  await tab.photo("sharp");
  assert.deepEqual(tab.problems, []);
}

async function missing(): Promise<void> {
  const tab = await open("?lang=es&scene=nope");
  await tab.until("document.getElementById('status').textContent.startsWith('Este enlace ya no funciona')");
  assert.equal(await tab.read("document.getElementById('progress').hidden"), true);
}

let failed = 0;
try {
  const [{ name }] = (await (await fetch(`${base}/scenes/index.json`)).json()) as [{ name: string }];
  const checks: Record<string, () => Promise<void>> = {
    cover, visit: () => visit(name), "measure spz": () => measure(name, "spz"), "measure sog": () => measure(name, "sog"), sharpen: () => sharpen(name), missing,
  }; // prettier-ignore
  const run = async ([title, check]: [string, () => Promise<void>]): Promise<void> => {
    try {
      await check();
      console.log(`  ok   ${title}`);
    } catch (error) {
      failed++;
      console.log(`  BAD  ${title}: ${(error as Error).message}`);
    }
  };
  await Promise.all(Object.entries(checks).map(run)); // each one has its own window
} finally {
  await browser.close();
}
process.exit(failed ? 1 : 0);
