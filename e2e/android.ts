/**
 * A pretend phone in the hands of a pretend person: it walks round the emulator's virtual room, reads the screen and
 * touches it. Its line can be slow, and can be cut. No packages needed.
 */
import { execFileSync } from "node:child_process";
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { connect as speakHttp2, type ClientHttp2Session } from "node:http2";
import { connect, createServer, type Socket } from "node:net";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

type Reply = Record<string, any>;

/** The data line between the phone and the storage. */
export class Line {
  private readonly open = new Set<Socket>();
  private budget = 0;
  private cutOff = false;

  /** `speed` in bytes per second. */
  constructor(from: number, to: number, speed: number) {
    setInterval(() => (this.budget = speed / 50), 20).unref();
    const server = createServer((phone) => {
      if (this.cutOff) return void phone.destroy();
      const storage = connect(to, "127.0.0.1");
      const wait = (data: Buffer): void => {
        if (this.budget <= 0) return void setTimeout(wait, 10, data);
        storage.write(data);
        phone.resume();
      };
      phone.on("data", (data: Buffer) => {
        this.budget -= data.length;
        phone.pause();
        wait(data);
      });
      storage.pipe(phone);
      for (const [one, other] of [[phone, storage], [storage, phone]] as const) {
        this.open.add(one);
        one.on("error", () => {});
        one.on("close", () => (this.open.delete(one), other.destroy()));
      }
    });
    server.listen(from, "127.0.0.1").unref();
  }
  cut(): void {
    this.cutOff = true;
    for (const socket of this.open) socket.destroy();
  }
  mend(): void {
    this.cutOff = false;
  }
}

/** Where the phone is, and where it points. The emulator only takes this through gRPC: one small message, made by hand. */
class Body {
  private readonly session: ClientHttp2Session;
  private readonly token: string;
  constructor(port: number, token: string) {
    [this.session, this.token] = [speakHttp2(`http://127.0.0.1:${port}`), token];
  }
  private set(what: number, values: number[]): Promise<void> {
    const numbers = Buffer.alloc(values.length * 4);
    values.forEach((value, i) => numbers.writeFloatLE(value, i * 4));
    const message = Buffer.concat([Buffer.from([0x08, what, 0x1a, numbers.length + 2, 0x0a, numbers.length]), numbers]);
    const head = Buffer.alloc(5);
    head.writeUInt32BE(message.length, 1);
    return new Promise((resolve, reject) => {
      const call = this.session.request({
        ":method": "POST", ":path": "/android.emulation.control.EmulatorController/setPhysicalModel",
        "content-type": "application/grpc", te: "trailers", authorization: `Bearer ${this.token}`,
      }); // prettier-ignore
      call.on("error", reject).on("end", resolve).resume();
      call.end(Buffer.concat([head, message]));
    });
  }
  async stand(yaw: number, pitch: number, height: number, reach: number): Promise<void> {
    const [turn, tilt] = [(yaw * Math.PI) / 180, (pitch * Math.PI) / 180];
    // It takes the turns about x, y and z in that order, and people turn first and tilt afterwards.
    const [sinY, cosY, sinX, cosX] = [Math.sin(turn), Math.cos(turn), Math.sin(tilt), Math.cos(tilt)];
    const angles = [Math.atan2(sinX, cosY * cosX), Math.asin(sinY * cosX), Math.atan2(-sinY * sinX, cosY)];
    // Around the middle of the room, looking across it.
    const place = [0.2 + reach * sinY, height, 1 + reach * cosY];
    await Promise.all([this.set(0, place), this.set(1, angles.map((angle) => (angle * 180) / Math.PI))]);
  }
  close(): void {
    this.session.close();
  }
}

export interface Leg {
  seconds: number;
  /** Degrees per second. */
  turning: number;
  /** Where it looks: 0 is straight ahead, and more is up. */
  pitch: number;
  /** How far from the middle of the room, in metres. At 0 they turn where they are, which looks right and is no good. */
  reach?: number;
}

export class Android {
  private readonly serial: string;
  private readonly app: string;
  private readonly folder: string;
  private yaw = 0;
  private pitch = 0;

  constructor(serial: string, app: string, folder: string) {
    [this.serial, this.app, this.folder] = [serial, app, folder];
    mkdirSync(folder, { recursive: true });
  }

  adb(...words: string[]): string {
    return execFileSync("adb", ["-s", this.serial, ...words], { encoding: "utf8", maxBuffer: 1 << 28, stdio: ["ignore", "pipe", "ignore"] });
  }
  shell(command: string): string {
    return this.adb("shell", command).trim();
  }
  open(): void {
    this.shell(`am start -n ${this.app}/.MainActivity`);
  }
  key(name: string): void {
    this.shell(`input keyevent KEYCODE_${name}`);
  }
  photo(name: string): void {
    const image = execFileSync("adb", ["-s", this.serial, "exec-out", "screencap", "-p"], { maxBuffer: 1 << 28 });
    writeFileSync(join(this.folder, `app-${name}.png`), image);
  }

  /** Walks round the room and turns to look across it, with hands that are never quite still. */
  async walk(...legs: Leg[]): Promise<void> {
    const running = "/run/user/" + process.getuid!() + "/avd/running";
    const notes = readdirSync(running).map((name) => readFileSync(join(running, name), "utf8"));
    const note = notes.find((text) => text.includes(`port.serial=${this.serial.split("-")[1]}`))!;
    const body = new Body(Number(/grpc\.port=(\d+)/.exec(note)![1]), /grpc\.token=(\S+)/.exec(note)![1]!);
    const started = Date.now();
    let before = started;
    for (const { seconds, turning, pitch, reach = 1.2 } of legs) {
      const end = Date.now() + seconds * 1000;
      while (Date.now() < end) {
        const now = Date.now();
        const [passed, t] = [(now - before) / 1000, (now - started) / 1000];
        before = now;
        this.yaw += turning * passed;
        this.pitch += Math.max(-15 * passed, Math.min(15 * passed, pitch - this.pitch));
        const [yaw, tilt, height] = [this.yaw + 0.4 * Math.sin(3.7 * t), this.pitch + 0.4 * Math.sin(5.1 * t), 0.4 + 0.01 * Math.sin(6 * t)];
        await body.stand(yaw, tilt, height, reach);
        await sleep(25);
      }
    }
    body.close();
  }

  /** What is written on a screen that is not a page: the camera, Android's own questions, the notifications. */
  screen(): { words: string; id: string; x: number; y: number }[] {
    for (let tries = 0; tries < 5; tries++) {
      const tree = this.adb("exec-out", "uiautomator", "dump", "/dev/tty");
      const nodes = [...tree.matchAll(/<node [^>]*>/g)].map(([node]) => {
        const value = (name: string): string => new RegExp(` ${name}="([^"]*)"`).exec(node)?.[1] ?? "";
        const [left, top, right, bottom] = value("bounds").match(/\d+/g)!.map(Number) as [number, number, number, number];
        const words = (value("text") || value("content-desc")).replaceAll("&#10;", "\n");
        return { words, id: value("resource-id").split("/").at(-1)!, x: (left + right) / 2, y: (top + bottom) / 2 };
      });
      if (nodes.length) return nodes;
    }
    throw new Error("the screen could not be read");
  }
  async touch(what: string): Promise<void> {
    for (let tries = 0; tries < 10; tries++) {
      const found = this.screen().findLast(({ words, id }) => words.startsWith(what) || id === what);
      if (found) return void this.shell(`input tap ${found.x} ${found.y}`);
      await sleep(500);
    }
    throw new Error(`there is no «${what}» in: ${this.screen().map(({ words }) => words).filter(Boolean).join(" | ")}`);
  }

  /** The words of the app's notifications. */
  notices(): string[] {
    const all = this.shell("dumpsys notification --noredact").split("NotificationRecord(").filter((one) => one.includes(`pkg=${this.app}`));
    return all.flatMap((one) => /android\.title=String \((.*)\)/.exec(one)?.[1] ?? []);
  }
  /** The jobs it has left to Android, such as `SendService`. */
  jobs(): { service: string; id: string }[] {
    const list = this.shell(`dumpsys jobscheduler ${this.app}`).matchAll(new RegExp(`JOB #\\w+/(-?\\d+): \\S+ ${this.app}/\\.(\\w+)`, "g"));
    return [...list].map(([, id, service]) => ({ service: service!, id: id! }));
  }

  /** The page the app is showing, through the WebView's debugging door. Only the builds for trying things have it. */
  async page(): Promise<Page> {
    for (let tries = 0; tries < 30; tries++) {
      try {
        const port = this.adb("forward", "tcp:0", `localabstract:webview_devtools_remote_${this.shell(`pidof ${this.app}`)}`).trim();
        const pages = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()) as Reply[];
        const socket = new WebSocket(pages.find(({ type }) => type === "page")!["webSocketDebuggerUrl"] as string);
        await new Promise((resolve, reject) => ([socket.onopen, socket.onerror] = [resolve, reject]));
        return new Page(this, socket);
      } catch {
        await sleep(300);
      }
    }
    throw new Error("the app does not show any page");
  }
}

export class Page {
  private readonly phone: Android;
  private readonly socket: WebSocket;
  private readonly waiting = new Map<number, (reply: Reply) => void>();
  private last = 0;

  constructor(phone: Android, socket: WebSocket) {
    [this.phone, this.socket] = [phone, socket];
    socket.onmessage = ({ data }) => {
      const reply = JSON.parse(data as string) as Reply;
      this.waiting.get(reply["id"])?.(reply);
    };
  }
  async read<T>(expression: string): Promise<T> {
    const id = ++this.last;
    const params = { expression, returnByValue: true, awaitPromise: true };
    this.socket.send(JSON.stringify({ id, method: "Runtime.evaluate", params }));
    const { result } = await new Promise<Reply>((resolve) => this.waiting.set(id, resolve));
    if (result.exceptionDetails) throw new Error(`${expression}: ${result.exceptionDetails.exception?.description}`);
    return result.result.value as T;
  }
  words(): Promise<string> {
    return this.read("document.body.innerText");
  }
  async until(words: string, seconds = 15): Promise<void> {
    for (let i = 0; i < seconds * 5; i++) {
      if ((await this.words()).includes(words)) return;
      await sleep(200);
    }
    throw new Error(`waited ${seconds} s for «${words}» in: ${(await this.words()).replaceAll("\n", " | ")}`);
  }
  async write(field: string, words: string): Promise<void> {
    const input = `document.querySelector("[name=${field}]")`;
    await this.read(`${input}.value = ${JSON.stringify(words)}, ${input}.dispatchEvent(new Event("input", { bubbles: true }))`);
  }
  /** Touches the screen itself, where those words are. */
  async touch(words: string): Promise<void> {
    await this.until(words);
    const at = await this.read<{ x: number; y: number }>(`(() => {
      const e = [...document.querySelectorAll("button, a, label")].find((e) => e.innerText.trim().startsWith(${JSON.stringify(words)}) && e.offsetParent);
      e.scrollIntoView({ block: "center", behavior: "instant" });
      const box = e.getBoundingClientRect();
      return { x: (box.x + box.width / 2) * devicePixelRatio, y: (box.y + box.height / 2) * devicePixelRatio };
    })()`);
    this.phone.shell(`input tap ${Math.round(at.x)} ${Math.round(at.y)}`);
    await sleep(300);
  }
  close(): void {
    this.socket.close();
  }
}
