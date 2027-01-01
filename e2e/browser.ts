/**
 * A real browser dressed up as a phone, driven through its debugging port. No packages needed.
 * BROWSER is the program to start, chromium by default; anything based on it works.
 *
 * Graphics run in software, so this needs no graphics card and says nothing about speed.
 */
import { spawn, type ChildProcess } from "node:child_process";
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

type Reply = Record<string, any>;
export interface Point {
  x: number;
  y: number;
}

export class Browser {
  private readonly waiting = new Map<number, (reply: Reply) => void>();
  private readonly listeners = new Map<string, (method: string, params: Reply) => void>();
  private last = 0;
  private readonly process: ChildProcess;
  private readonly socket: WebSocket;
  private readonly profile: string;
  readonly folder: string;

  private constructor(process: ChildProcess, socket: WebSocket, folder: string, profile: string) {
    [this.process, this.socket, this.folder, this.profile] = [process, socket, folder, profile];
    socket.onmessage = ({ data }) => {
      const message = JSON.parse(data as string) as Reply;
      if (message["id"]) this.waiting.get(message["id"])?.(message);
      else this.listeners.get(message["sessionId"])?.(message["method"], message["params"]);
    };
  }

  /** Screenshots go to `folder`. */
  static async start(folder: string): Promise<Browser> {
    mkdirSync(folder, { recursive: true });
    const [program = "chromium", ...before] = (process.env["BROWSER"] ?? "chromium").split(" ");
    const port = 9300 + (process.pid % 500);
    const profile = `/tmp/dentro-check-${port}`;
    const child = spawn(program, [
      ...before, "--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
      "--accept-lang=es-ES", // the checks look for the Spanish words, and the browser in CI comes in English
      "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-first-run", "--mute-audio", "about:blank",
    ], { stdio: "ignore" }); // prettier-ignore
    for (let tries = 0; tries < 80; tries++) {
      try {
        const { webSocketDebuggerUrl } = (await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()) as Reply;
        const socket = new WebSocket(webSocketDebuggerUrl as string);
        await new Promise((resolve, reject) => ([socket.onopen, socket.onerror] = [resolve, reject]));
        return new Browser(child, socket, folder, profile);
      } catch {
        await sleep(250);
      }
    }
    child.kill();
    throw new Error("the browser did not start");
  }

  async send(method: string, params: Reply = {}, sessionId?: string): Promise<Reply> {
    const id = ++this.last;
    const reply = await new Promise<Reply>((resolve) => {
      this.waiting.set(id, resolve);
      this.socket.send(JSON.stringify({ id, method, params, sessionId }));
    });
    this.waiting.delete(id);
    if (reply["error"]) throw new Error(`${method}: ${reply["error"].message}`);
    return reply["result"];
  }

  /** A phone of its own: nothing is shared with the others, as if it belonged to somebody else. */
  async phone(): Promise<Phone> {
    const { browserContextId } = await this.send("Target.createBrowserContext");
    return new Phone(this, browserContextId as string);
  }

  listen(session: string, hear: (method: string, params: Reply) => void): void {
    this.listeners.set(session, hear);
  }

  async close(): Promise<void> {
    const gone = new Promise((resolve) => this.process.once("exit", resolve));
    await this.send("Browser.close").catch(() => {});
    await Promise.race([gone, sleep(5000)]); // it writes its profile as it leaves
    this.process.kill();
    // A hundred megabytes, and on many computers that folder lives in memory.
    rmSync(this.profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  }
}

export class Phone {
  private readonly browser: Browser;
  private readonly context: string;
  constructor(browser: Browser, context: string) {
    [this.browser, this.context] = [browser, context];
  }

  /** `desk` opens it as a computer with a mouse would. */
  async open(url: string, desk = false): Promise<Tab> {
    const options = { url: "about:blank", newWindow: true, browserContextId: this.context };
    const { targetId } = await this.browser.send("Target.createTarget", options);
    const { sessionId } = await this.browser.send("Target.attachToTarget", { targetId, flatten: true });
    const tab = new Tab(this.browser, sessionId as string);
    for (const domain of ["Runtime", "Page", "DOM", "Log"]) await tab.send(`${domain}.enable`);
    const size = desk ? { width: 1000, height: 640 } : { width: 412, height: 892 };
    await tab.send("Emulation.setDeviceMetricsOverride", { ...size, deviceScaleFactor: 1, mobile: !desk });
    await tab.send("Emulation.setTouchEmulationEnabled", { enabled: !desk });
    await tab.go(url);
    return tab;
  }
}

export class Tab {
  /** Whatever the page complained about: errors, and anything its security policy blocked. */
  readonly problems: string[] = [];
  private readonly browser: Browser;
  private readonly session: string;
  private allowed = Infinity;
  private filtered = "";

  constructor(browser: Browser, session: string) {
    [this.browser, this.session] = [browser, session];
    browser.listen(session, (method, params) => {
      if (method === "Runtime.exceptionThrown") this.problems.push(params["exceptionDetails"].exception?.description ?? "exception");
      if (method === "Runtime.consoleAPICalled" && params["type"] === "error") {
        this.problems.push(params["args"].map((a: Reply) => a["value"] ?? a["description"]).join(" "));
      }
      if (method === "Log.entryAdded" && params["entry"].source === "security") this.problems.push(params["entry"].text);
      if (method === "Fetch.requestPaused") void this.decide(params["requestId"], params["request"].method).catch(() => {});
    });
  }

  send(method: string, params: Reply = {}): Promise<Reply> {
    return this.browser.send(method, params, this.session);
  }
  async go(url: string): Promise<void> {
    await this.send("Page.navigate", { url });
  }
  async close(): Promise<void> {
    await this.send("Page.close");
  }
  /** Lets this many more requests like `pattern` through, and cuts the line for the rest, at the same point every time. */
  async allow(pattern: string, method: string, count: number): Promise<void> {
    this.allowed = count;
    if (this.filtered === method) return;
    this.filtered = method;
    await this.send("Fetch.enable", { patterns: [{ urlPattern: pattern }] });
  }
  private async decide(requestId: string, method: string): Promise<void> {
    if (method !== this.filtered || this.allowed-- > 0) await this.send("Fetch.continueRequest", { requestId });
    else await this.send("Fetch.failRequest", { requestId, errorReason: "InternetDisconnected" });
  }
  async read<T>(expression: string): Promise<T> {
    const { result, exceptionDetails } = await this.send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (exceptionDetails) throw new Error(`${expression}: ${exceptionDetails.exception?.description}`);
    return result.value as T;
  }
  async until(expression: string, seconds = 20): Promise<void> {
    for (let i = 0; i < seconds * 5; i++) {
      if (await this.read<boolean>(`Boolean(${expression})`).catch(() => false)) return;
      await sleep(200);
    }
    const seen = await this.read<string>("document.body.innerText.slice(0, 400)").catch(() => "");
    throw new Error(`waited ${seconds} s for ${expression}\n    problems: ${this.problems.join("; ")}\n    on screen: ${seen.replaceAll("\n", " | ")}`);
  }
  untilText(words: string, seconds?: number): Promise<void> {
    return this.until(`document.body.innerText.includes(${JSON.stringify(words)})`, seconds);
  }

  async photo(name: string, whole = false): Promise<Buffer> {
    const options = { format: "png", captureBeyondViewport: whole };
    const image = Buffer.from((await this.send("Page.captureScreenshot", options))["data"], "base64");
    writeFileSync(join(this.browser.folder, `${name}.png`), image);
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

  touch(type: string, points: Point[]): Promise<Reply> {
    return this.send("Input.dispatchTouchEvent", { type, touchPoints: points });
  }
  /** Finds something by the words on it, the way a person does, and taps it. */
  async tap(words: string, within = "button, a, label, summary"): Promise<void> {
    const find = `[...document.querySelectorAll(${JSON.stringify(within)})].find((e) => e.innerText.trim().startsWith(${JSON.stringify(words)}) && e.offsetParent)`;
    await this.until(`${find} && !${find}.disabled`, 15);
    const at = await this.read<Point>(
      `(() => { const e = ${find}; e.scrollIntoView({ block: "center", behavior: "instant" }); const b = e.getBoundingClientRect(); return { x: b.x + b.width / 2, y: b.y + b.height / 2 }; })()`,
    );
    await this.touch("touchStart", [at]);
    await this.touch("touchEnd", []);
  }
  async type(selector: string, words: string): Promise<void> {
    await this.read(`document.querySelector(${JSON.stringify(selector)}).focus()`);
    await this.send("Input.insertText", { text: words });
  }
  async choose(selector: string, file: string): Promise<void> {
    const { root } = await this.send("DOM.getDocument");
    const { nodeId } = await this.send("DOM.querySelector", { nodeId: root.nodeId, selector });
    await this.send("DOM.setFileInputFiles", { nodeId, files: [file] });
  }
}
