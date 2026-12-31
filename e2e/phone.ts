/**
 * How long somebody waits after opening a link on a phone: the one plugged in by USB.
 *
 *   node e2e/phone.ts LINK [VISITS]            the browser slows itself down to each of the networks below
 *   node e2e/phone.ts LINK [VISITS] NETWORK    only to that one
 *   node e2e/phone.ts LINK [VISITS] mobile     through the phone's own SIM, with the wifi off during each visit
 *
 * A network the browser imitates is always the same, and leaves out what it takes to open an encrypted connection with
 * each server: about half a second more in the slowest one. The real one has it all, and changes with place and hour.
 */
import { execFileSync } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const NETWORKS: Record<string, { latency: number; megabits: number } | null> = {
  "4G": { latency: 170, megabits: 9 }, // the profile WebPageTest calls 4G
  LTE: { latency: 70, megabits: 12 },
  "busy 4G": { latency: 100, megabits: 4 }, // what a real one gave on New Year's Eve
  USB: null,
};
const [link, visits = "3", only] = process.argv.slice(2);
if (!link) throw new Error("which link?");

const adb = (...what: string[]): string => execFileSync("adb", what, { encoding: "utf8" }).trim();
// Opened the way a person would. A tab opened from here stays in the background, where nothing is drawn.
const blank = `${new URL(link).origin}/robots.txt?visit=${Date.now()}`;
adb("shell", `am start -a android.intent.action.VIEW -d '${blank}'`);
let socket: string | undefined;
for (let i = 0; i < 20 && !socket; i++) {
  await sleep(500);
  socket = adb("shell", "cat /proc/net/unix").match(/@(\w+_devtools_remote)\b/)?.[1];
}
if (!socket) throw new Error("the phone's browser cannot be driven from here");
await sleep(1500);
const port = adb("forward", "tcp:0", `localabstract:${socket}`);
type Reply = Record<string, any>;

const ask = (what: string): Promise<Response> => fetch(`http://127.0.0.1:${port}/json/${what}`, { signal: AbortSignal.timeout(5000) });
const tab = ((await ask("list").then((answer) => answer.json())) as Reply[]).find((one) => one["url"] === blank);
if (!tab) throw new Error("the phone did not open the page");

const setting = (name: string): boolean => adb("shell", "settings get global", name) === "1";
const wifi = setting("wifi_on");
if (only === "mobile" && !setting("mobile_data")) throw new Error("the phone's mobile data is off");

function connectedBy(): string | undefined {
  const all = adb("shell", "dumpsys connectivity");
  const id = all.match(/Active default network: (\d+)/)?.[1];
  const [, transport, able] = all.match(new RegExp(`NetworkAgentInfo\\{network\\{${id}\\}.*?Transports: (\\w+) Capabilities: (\\S+)`)) ?? [];
  return able?.includes("VALIDATED") ? transport : undefined; // connected, and with the internet behind it
}

/** Through its SIM, just connected: no connection is left open from before, so each visit has to open its own. */
async function connectAgain(): Promise<void> {
  adb("shell", "svc wifi disable; svc data disable");
  for (const [order, expected] of [["", undefined], ["svc data enable", "CELLULAR"]] as const) {
    if (order) adb("shell", order);
    for (let i = 0; connectedBy() !== expected; i++) {
      if (i === 40) throw new Error("the phone does not change its network");
      await sleep(250);
    }
  }
  await sleep(4000); // nobody opens a link the very moment their phone finds a network
}

async function visit(network: string): Promise<Reply> {
  const channel = new WebSocket(tab!["webSocketDebuggerUrl"]);
  await new Promise((resolve, reject) => ([channel.onopen, channel.onerror] = [resolve, reject]));
  const waiting = new Map<number, (reply: Reply) => void>();
  channel.onmessage = ({ data }) => {
    const reply = JSON.parse(data as string) as Reply;
    waiting.get(reply["id"])?.(reply["result"] ?? {});
  };
  const send = (method: string, params: Reply = {}): Promise<Reply> =>
    new Promise((resolve) => {
      waiting.set(waiting.size + 1, resolve);
      channel.send(JSON.stringify({ id: waiting.size, method, params }));
    });
  try {
    await send("Page.enable");
    await send("Network.enable");
    await send("Network.setCacheDisabled", { cacheDisabled: true });
    await send("Page.navigate", { url: "about:blank" });
    await sleep(300);
    if (network === "mobile") await connectAgain();
    const limits = NETWORKS[network];
    if (limits) {
      const speed = (limits.megabits * 1e6) / 8;
      const conditions = { offline: false, latency: limits.latency, downloadThroughput: speed, uploadThroughput: speed };
      await send("Network.emulateNetworkConditions", conditions);
    }
    await send("Page.addScriptToEvaluateOnNewDocument", {
      source: `new MutationObserver(() => {
        const title = document.getElementById("title");
        if (title && title.textContent !== "Dentro") window.namedAt ??= performance.now();
        const { ready, splats } = document.documentElement.dataset;
        if (ready) window.readyAt ??= performance.now();
        if (ready && (splats ?? 250_000) >= 250_000) window.sharpAt ??= performance.now();
      }).observe(document, { subtree: true, childList: true, characterData: true, attributes: true });`,
    });
    await send("Page.navigate", { url: link });
    for (let i = 0; i < 125; i++) {
      await sleep(200);
      const seen = await send("Runtime.evaluate", {
        returnByValue: true,
        expression: `window.sharpAt && {
          connected: performance.getEntriesByType("navigation")[0].requestStart, answered: performance.getEntriesByType("navigation")[0].responseStart,
          cover: performance.getEntriesByName("first-contentful-paint")[0]?.startTime, name: window.namedAt, inside: window.readyAt, sharp: window.sharpAt,
          megabytes: performance.getEntriesByType("resource").reduce((sum, r) => sum + r.transferSize, 0) / 1e6,
          slowest: performance.getEntriesByType("resource").map((r) => [r.name.split("/").pop().split("?")[0], Math.round(r.startTime), Math.round(r.responseEnd)]),
        }`,
      });
      if (seen["result"]?.value) return seen["result"].value;
    }
    throw new Error("25 seconds went by and the place did not open");
  } finally {
    channel.close(); // and with it goes everything that was asked of the tab
  }
}

const median = (values: number[]): number => values.toSorted((a, b) => a - b)[Math.floor(values.length / 2)]!;
const seconds = (values: number[]): string => `${(median(values) / 1000).toFixed(1)} s`;
try {
  console.log(`${adb("shell", "getprop", "ro.product.model")}, median of ${visits} first visits\n`);
  console.log("| Network | Cover | Name of the place | Inside | Sharp |\n| --- | --- | --- | --- | --- |");
  for (const network of only ? [only] : Object.keys(NETWORKS)) {
    const seen: Reply[] = [];
    for (let i = 0; i < Number(visits); i++) seen.push(await visit(network));
    const of = (what: string): number[] => seen.map((one) => one[what] as number);
    console.log(`| ${network} | ${["cover", "name", "inside", "sharp"].map((what) => seconds(of(what))).join(" | ")} |`);
    if (process.env["DETAILS"]) console.log(JSON.stringify(seen));
  }
} finally {
  if (only === "mobile") adb("shell", `svc data enable; svc wifi ${wifi ? "enable" : "disable"}`);
  await ask(`close/${tab["id"]}`);
  adb("forward", "--remove", `tcp:${port}`);
}
