/**
 * How long somebody waits after opening a link on a phone: the one plugged in by USB, slowed down to a mobile network.
 *
 *   node e2e/phone.ts LINK [VISITS]
 *
 * The browser itself limits the network, so the phone's speed is real and the network is not. It leaves out what it
 * takes to open an encrypted connection with each server, which is about half a second more in the slowest one.
 */
import { execFileSync } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";

const NETWORKS: Record<string, { latency: number; megabits: number } | null> = {
  "4G": { latency: 170, megabits: 9 }, // the profile WebPageTest calls 4G
  LTE: { latency: 70, megabits: 12 },
  USB: null,
};
const [link, visits = "3"] = process.argv.slice(2);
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
        if (document.documentElement.dataset.ready) window.readyAt ??= performance.now();
      }).observe(document, { subtree: true, childList: true, characterData: true, attributes: true });`,
    });
    await send("Page.navigate", { url: link });
    for (let i = 0; i < 125; i++) {
      await sleep(200);
      const seen = await send("Runtime.evaluate", {
        returnByValue: true,
        expression: `window.readyAt && {
          cover: performance.getEntriesByName("first-contentful-paint")[0]?.startTime, name: window.namedAt, inside: window.readyAt,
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
  console.log("| Network | Cover | Name of the place | Inside |\n| --- | --- | --- | --- |");
  for (const network of Object.keys(NETWORKS)) {
    const seen: Reply[] = [];
    for (let i = 0; i < Number(visits); i++) seen.push(await visit(network));
    const of = (what: string): number[] => seen.map((one) => one[what] as number);
    console.log(`| ${network} | ${seconds(of("cover"))} | ${seconds(of("name"))} | ${seconds(of("inside"))} |`);
    if (process.env["DETAILS"]) console.log(JSON.stringify(seen));
  }
} finally {
  await ask(`close/${tab["id"]}`);
  adb("forward", "--remove", `tcp:${port}`);
}
