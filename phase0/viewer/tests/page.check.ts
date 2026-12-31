/**
 * Opens the page in a real browser, dressed up as a phone, and uses it like a visitor would.
 *
 *   BROWSER="chromium" node viewer/tests/page.check.ts http://127.0.0.1:8000 SCREENSHOT_FOLDER
 *
 * Graphics run in software, so this needs no graphics card and says nothing about speed.
 */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

const [base = "http://127.0.0.1:8000", folder = "screenshots"] = process.argv.slice(2);
const [program = "chromium", ...before] = (process.env["BROWSER"] ?? "chromium").split(" ");
const port = 9300 + (process.pid % 500);
mkdirSync(folder, { recursive: true });

const browser = spawn(program, [
  ...before, "--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=/tmp/dentro-check-${port}`,
  "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-first-run", "--mute-audio", "about:blank",
], { stdio: "ignore" }); // prettier-ignore

type Reply = Record<string, any>;
async function connect(): Promise<WebSocket> {
  for (let tries = 0; tries < 60; tries++) {
    try {
      const { webSocketDebuggerUrl } = (await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()) as Reply;
      const socket = new WebSocket(webSocketDebuggerUrl as string);
      await new Promise((resolve, reject) => {
        socket.onopen = resolve;
        socket.onerror = reject;
      });
      return socket;
    } catch {
      await sleep(250);
    }
  }
  throw new Error("the browser did not start");
}

const socket = await connect();
const waiting = new Map<number, (reply: Reply) => void>();
const problems = new Map<string, string[]>();
let last = 0;
socket.onmessage = ({ data }) => {
  const message = JSON.parse(data as string) as Reply;
  if (message["id"]) return waiting.get(message["id"])?.(message);
  const { method, params, sessionId } = message;
  if (method === "Runtime.exceptionThrown") problems.get(sessionId)?.push(params.exceptionDetails.exception?.description ?? "exception");
  if (method === "Runtime.consoleAPICalled" && params.type === "error") {
    problems.get(sessionId)?.push(params.args.map((a: Reply) => a["value"] ?? a["description"]).join(" "));
  }
};
const send = async (method: string, params: Reply = {}, sessionId?: string): Promise<Reply> => {
  const id = ++last;
  const reply = await new Promise<Reply>((resolve) => {
    waiting.set(id, resolve);
    socket.send(JSON.stringify({ id, method, params, sessionId }));
  });
  waiting.delete(id);
  if (reply["error"]) throw new Error(`${method}: ${reply["error"].message}`);
  return reply["result"];
};

class Tab {
  readonly session: string;
  constructor(session: string) {
    this.session = session;
    problems.set(session, []);
  }
  static async open(path: string): Promise<Tab> {
    const { targetId } = await send("Target.createTarget", { url: "about:blank", newWindow: true });
    const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
    const tab = new Tab(sessionId);
    await tab.send("Runtime.enable");
    await tab.send("Page.enable");
    await tab.send("Emulation.setDeviceMetricsOverride", { width: 412, height: 892, deviceScaleFactor: 1, mobile: true });
    await tab.send("Emulation.setTouchEmulationEnabled", { enabled: true });
    await tab.send("Page.navigate", { url: `${base}/${path}` });
    return tab;
  }
  send(method: string, params: Reply = {}): Promise<Reply> {
    return send(method, params, this.session);
  }
  async read<T>(expression: string): Promise<T> {
    return (await this.send("Runtime.evaluate", { expression, returnByValue: true }))["result"].value as T;
  }
  async until(expression: string, seconds = 40): Promise<void> {
    for (let i = 0; i < seconds * 5; i++) {
      if (await this.read<boolean>(expression)) return;
      await sleep(200);
    }
    throw new Error(`waited ${seconds} s for ${expression}. Problems: ${problems.get(this.session)?.join("; ")}`);
  }
  async photo(name: string): Promise<Buffer> {
    const image = Buffer.from((await this.send("Page.captureScreenshot", { format: "png" }))["data"], "base64");
    writeFileSync(join(folder, `${name}.png`), image);
    return image;
  }
  /** Waits until the view stops moving, however slow this machine is, and returns that picture. */
  async rest(name: string, tries = 15): Promise<Buffer> {
    let before = await this.photo(name);
    for (let i = 0; i < tries; i++) {
      await sleep(700);
      const now = await this.photo(name);
      if (now.equals(before)) return now;
      before = now;
    }
    throw new Error("the view never rests, although nobody touches it");
  }
  touch(type: string, points: { x: number; y: number }[]): Promise<Reply> {
    return this.send("Input.dispatchTouchEvent", { type, touchPoints: points });
  }
  get problems(): string[] {
    return problems.get(this.session) ?? [];
  }
}

async function cover(): Promise<void> {
  for (const [lang, words] of [["es", "Elijan un sitio"], ["en", "Choose a place"]] as const) {
    const tab = await Tab.open(`?lang=${lang}`);
    await tab.until("document.querySelectorAll('#places a').length > 0");
    assert.equal(await tab.read("document.getElementById('status').textContent"), words);
    assert.equal(await tab.read("document.documentElement.lang"), lang);
    if (lang === "es") await tab.photo("cover");
    assert.deepEqual(tab.problems, []);
  }
}

async function visit(scene: string): Promise<void> {
  const tab = await Tab.open(`?lang=es&scene=${scene}&format=spz&splats=10000&dpr=1`);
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
  const tab = await Tab.open(`?scene=${scene}&format=${format}&splats=10000&dpr=1&measure=3&device=check`);
  await tab.until("document.documentElement.dataset.measured === 'yes'");
  assert.deepEqual(tab.problems, []);
}

async function missing(): Promise<void> {
  const tab = await Tab.open("?lang=es&scene=nope");
  await tab.until("document.getElementById('status').textContent.startsWith('No se ha podido')");
  assert.equal(await tab.read("document.getElementById('progress').hidden"), true);
}

let failed = 0;
try {
  const [{ name }] = (await (await fetch(`${base}/scenes/index.json`)).json()) as [{ name: string }];
  const checks: Record<string, () => Promise<void>> = {
    cover, visit: () => visit(name), "measure spz": () => measure(name, "spz"), "measure sog": () => measure(name, "sog"), missing,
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
  await send("Browser.close").catch(() => {});
  browser.kill();
}
process.exit(failed ? 1 : 0);
