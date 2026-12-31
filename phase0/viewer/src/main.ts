import { SparkRenderer, SplatMesh } from "@sparkjsdev/spark";
import * as THREE from "three";

import { text } from "./i18n.ts";
import { summarize } from "./meter.ts";
import { tiltRange, verticalAngle } from "./lens.ts";
import { buildWalk, entrance, keepInside, nearestStop, stroll, turn, viewAt, type Frame, type Vec3, type Walk } from "./walk.ts";

interface Variant {
  file: string;
  format: string;
  splats: number;
  bytes: number;
}
interface Place {
  name: string;
  title: string;
  fovY: number;
  aspect: number;
  /** Average colours of the top and the bottom of the recording, shown where nothing was recorded. */
  backdrop: [string, string];
  roamRadius: number;
  /** Whom to thank when somebody else took the pictures. */
  credits?: { text: string; link: string }[];
  frames: Frame[];
  variants: Variant[];
}

const WALK_SPEED = 1.0; // metres per second
const EASING = 5; // per second

const element = <T extends HTMLElement>(id: string): T => document.getElementById(id) as T;
const canvas = element<HTMLCanvasElement>("view");
const cover = element("cover");
const status = element("status");
const query = new URLSearchParams(location.search);
const touch = matchMedia("(pointer: coarse)").matches;
const numberFrom = (key: string, fallback: number): number => Number(query.get(key)) || fallback;

async function json<T>(url: string): Promise<T> {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return (await response.json()) as T;
}

function choosePlace(places: { name: string; title: string }[]): void {
  status.textContent = places.length ? text.choose : text.empty;
  for (const place of places) {
    const link = document.createElement("a");
    link.href = `?${new URLSearchParams({ ...Object.fromEntries(query), scene: place.name })}`;
    link.textContent = place.title;
    element("places").append(link);
  }
}

/** The asked-for variant, or the smallest file when nothing was asked for. */
function chooseVariant(place: Place): Variant {
  const [format, splats] = [query.get("format"), Number(query.get("splats"))];
  const fitting = place.variants.filter((v) => (!format || v.format === format) && (!splats || v.splats <= splats));
  const pool = fitting.length ? fitting : place.variants;
  const best = splats ? pool.toSorted((a, b) => b.splats - a.splats)[0] : pool.toSorted((a, b) => a.bytes - b.bytes)[0];
  if (!best) throw new Error("the scene has nothing to show");
  return best;
}

/** A soft gradient from the colours of the place, so its unrecorded edges are not black. */
function backdrop([top, bottom]: [string, string]): THREE.Texture {
  const paper = document.createElement("canvas");
  [paper.width, paper.height] = [2, 256];
  const pen = paper.getContext("2d")!;
  const gradient = pen.createLinearGradient(0, 90, 0, 166);
  gradient.addColorStop(0, top);
  gradient.addColorStop(1, bottom);
  pen.fillStyle = gradient;
  pen.fillRect(0, 0, 2, 256);
  const texture = new THREE.CanvasTexture(paper);
  texture.mapping = THREE.EquirectangularReflectionMapping;
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

class Visitor {
  position: Vec3;
  yaw: number;
  pitch: number;
  touring = false;
  walking = 0;
  tilt: [number, number] = [-1.2, 1.2];
  strafing = 0;
  private along = 0;
  private aim: { yaw: number; pitch: number };
  private readonly walk: Walk;
  private readonly radius: number;

  constructor(walk: Walk, radius: number) {
    this.walk = walk;
    this.radius = radius;
    const start = viewAt(walk, entrance(walk) * walk.spacing);
    this.position = [...start.p];
    [this.yaw, this.pitch] = [start.yaw, start.pitch];
    this.aim = { yaw: this.yaw, pitch: this.pitch };
  }

  startTour(): void {
    this.along = nearestStop(this.walk, this.position, this.yaw) * this.walk.spacing;
    this.touring = true;
  }

  look(dYaw: number, dPitch: number): void {
    this.touring = false;
    this.aim.yaw += dYaw;
    this.aim.pitch = THREE.MathUtils.clamp(this.aim.pitch + dPitch, ...this.tilt);
  }

  step(seconds: number): void {
    const ease = 1 - Math.exp(-EASING * seconds);
    let goal = this.position;
    if (this.touring) {
      this.along = stroll(this.walk, this.along, seconds);
      const view = viewAt(this.walk, this.along);
      this.aim = { yaw: view.yaw, pitch: view.pitch };
      goal = view.p;
    } else {
      const stride = WALK_SPEED * seconds;
      const [sin, cos] = [Math.sin(this.yaw), Math.cos(this.yaw)];
      const x = this.position[0] + stride * (-sin * this.walking + cos * this.strafing);
      const z = this.position[2] + stride * (-cos * this.walking - sin * this.strafing);
      goal = keepInside(this.walk, [x, this.position[1], z], this.radius);
      if (this.walking || this.strafing) [this.position[0], this.position[2]] = [goal[0], goal[2]];
      else goal = [this.position[0], goal[1], this.position[2]];
    }
    for (const axis of [0, 1, 2] as const) this.position[axis] += (goal[axis] - this.position[axis]) * ease;
    this.yaw += turn(this.yaw, this.aim.yaw) * (this.touring ? ease : Math.min(1, ease * 3));
    this.pitch += (this.aim.pitch - this.pitch) * (this.touring ? ease : Math.min(1, ease * 3));
  }
}

function connect(visitor: Visitor, camera: THREE.PerspectiveCamera): void {
  const tour = element<HTMLButtonElement>("tour");
  const walk = element<HTMLButtonElement>("walk");
  const hint = element("hint");
  const showTour = (): void => {
    tour.textContent = visitor.touring ? text.stopTour : text.startTour;
    tour.setAttribute("aria-pressed", String(visitor.touring));
  };
  const takeOver = (): void => {
    visitor.touring = false;
    hint.classList.add("gone");
    showTour();
  };
  tour.addEventListener("click", () => {
    if (visitor.touring) visitor.touring = false;
    else visitor.startTour();
    showTour();
  });

  let finger: { id: number; x: number; y: number } | null = null;
  canvas.addEventListener("pointerdown", (event) => {
    if (finger) return;
    finger = { id: event.pointerId, x: event.clientX, y: event.clientY };
    canvas.setPointerCapture(event.pointerId);
    canvas.classList.add("dragging");
    takeOver();
  });
  canvas.addEventListener("pointermove", (event) => {
    if (finger?.id !== event.pointerId) return;
    // The point under the finger stays under it, as if turning the room by hand.
    const perPixel = THREE.MathUtils.degToRad(camera.fov) / canvas.clientHeight;
    visitor.look((event.clientX - finger.x) * perPixel, (event.clientY - finger.y) * perPixel);
    finger = { id: event.pointerId, x: event.clientX, y: event.clientY };
  });
  const release = (event: PointerEvent): void => {
    if (finger?.id !== event.pointerId) return;
    finger = null;
    canvas.classList.remove("dragging");
  };
  canvas.addEventListener("pointerup", release);
  canvas.addEventListener("pointercancel", release);

  const hold = (held: boolean): void => {
    visitor.walking = held ? 1 : 0;
    walk.classList.toggle("held", held);
    if (held) takeOver();
  };
  walk.addEventListener("pointerdown", (event) => {
    walk.setPointerCapture(event.pointerId);
    hold(true);
  });
  for (const end of ["pointerup", "pointercancel", "lostpointercapture"] as const) walk.addEventListener(end, () => hold(false));
  walk.addEventListener("contextmenu", (event) => event.preventDefault());

  const pressed = new Set<string>();
  const keys = (event: KeyboardEvent, down: boolean): void => {
    const known = ["KeyW", "ArrowUp", "KeyS", "ArrowDown", "KeyA", "ArrowLeft", "KeyD", "ArrowRight"];
    if (event.ctrlKey || event.metaKey || event.altKey || !known.includes(event.code)) return;
    event.preventDefault();
    if (down) pressed.add(event.code);
    else pressed.delete(event.code);
    const axis = (plus: string[], minus: string[]): number =>
      Number(plus.some((k) => pressed.has(k))) - Number(minus.some((k) => pressed.has(k)));
    visitor.walking = axis(["KeyW", "ArrowUp"], ["KeyS", "ArrowDown"]);
    visitor.strafing = axis(["KeyD", "ArrowRight"], ["KeyA", "ArrowLeft"]);
    if (down) takeOver();
  };
  addEventListener("keydown", (event) => keys(event, true));
  addEventListener("keyup", (event) => keys(event, false));
  addEventListener("blur", () => {
    pressed.clear();
    [visitor.walking, visitor.strafing] = [0, 0];
    hold(false);
  });

  hint.querySelector("span")!.textContent = text.look;
  walk.querySelector("strong")!.textContent = text.walk;
  walk.querySelector("small")!.textContent = text.walkHow;
  showTour();
  element("controls").hidden = false;
  hint.hidden = false;
  setTimeout(() => hint.classList.add("gone"), 9000);
}

async function open(name: string): Promise<void> {
  const folder = `scenes/${encodeURIComponent(name)}`;
  const place = await json<Place>(`${folder}/scene.json`);
  const variant = chooseVariant(place);
  const walk = buildWalk(place.frames);
  element("title").textContent = place.title;
  document.title = `${place.title} · Dentro`;
  for (const credit of place.credits ?? []) {
    const link = document.createElement("a");
    [link.textContent, link.href, link.target, link.rel] = [credit.text, credit.link, "_blank", "noopener noreferrer"];
    element("credits").append(link);
  }

  const pixelRatio = Math.min(devicePixelRatio, numberFrom("dpr", touch ? 1.5 : 2));
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: "high-performance" });
  renderer.setPixelRatio(pixelRatio);
  const scene = new THREE.Scene();
  scene.background = backdrop(place.backdrop);
  const visitor = new Visitor(walk, place.roamRadius);
  const camera = new THREE.PerspectiveCamera(place.fovY, 1, 0.05, 500);
  camera.rotation.order = "YXZ";
  const fit = (): void => {
    renderer.setSize(innerWidth, innerHeight, false);
    camera.aspect = innerWidth / innerHeight;
    camera.fov = verticalAngle(place, camera.aspect);
    visitor.tilt = tiltRange(place.frames, place.fovY, camera.fov);
    camera.updateProjectionMatrix();
  };
  fit();
  addEventListener("resize", fit);

  // Brush blends splats in order of depth while it trains. Spark's default, distance, looks up to 2 dB worse.
  const maxStdDev = Math.sqrt(numberFrom("spread", touch ? 5 : 8));
  scene.add(new SparkRenderer({ renderer, sortRadial: false, maxStdDev }));
  element("progress").hidden = false;
  const bar = element("progress").firstElementChild as HTMLElement;
  const splats = new SplatMesh({
    url: `${folder}/${variant.file}`,
    onProgress: (event) => {
      bar.style.width = `${Math.min(100, (100 * event.loaded) / (event.total || variant.bytes))}%`;
    },
  });
  await splats.initialized;
  const loadedAt = performance.now();
  scene.add(splats);

  const seconds = numberFrom("measure", 0);
  const gaps: number[] = [];
  let [last, shown, shownAt] = [performance.now(), 0, 0];
  let measuring = false;

  const finish = async (): Promise<void> => {
    renderer.setAnimationLoop(null);
    const rate = summarize(gaps);
    const box = splats.getBoundingBox();
    const bounds = [...box.min.toArray(), ...box.max.toArray()].map((value) => Math.round(value * 100) / 100);
    const result = {
      scene: name, file: variant.file, format: variant.format, splats: splats.splats?.getNumSplats() ?? 0,
      bytes: variant.bytes, device: query.get("device") ?? "unknown", pixelRatio,
      canvas: `${canvas.width}x${canvas.height}`, loadedMs: Math.round(loadedAt), shownMs: Math.round(shownAt), bounds, ...rate,
    }; // prettier-ignore
    const meter = element<HTMLOutputElement>("meter");
    meter.hidden = false;
    meter.textContent = `${result.splats} splats\n${rate.fps} fps (${rate.fpsSlowest} min)\n${result.shownMs} ms`;
    const saved = await fetch("api/measurements", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(result),
    }); // prettier-ignore
    document.documentElement.dataset["measured"] = "yes";
    const { next } = (await saved.json()) as { next: string | null };
    if (next) location.replace(`?${next}`);
  };

  renderer.setAnimationLoop((now) => {
    const gap = now - last;
    last = now;
    visitor.step(Math.min(gap / 1000, 0.1));
    camera.position.set(...visitor.position);
    camera.rotation.set(visitor.pitch, visitor.yaw, 0);
    renderer.render(scene, camera);

    // Splats are sorted off the main thread, so the first frames may still be empty.
    if (++shown === 4) {
      shownAt = performance.now();
      canvas.classList.add("ready");
      cover.classList.add("gone");
      connect(visitor, camera);
      if (seconds || !matchMedia("(prefers-reduced-motion: reduce)").matches) element("tour").click();
      document.documentElement.dataset["ready"] = "yes";
    }
    if (!seconds || shown < 4) return;
    const elapsed = now - shownAt;
    if (elapsed > 2000 && document.visibilityState === "visible") {
      if (measuring) gaps.push(gap);
      measuring = true;
    }
    if (elapsed > 2000 + seconds * 1000) void finish();
  });
  canvas.addEventListener("webglcontextlost", () => fail(new Error("the graphics context was lost")));
}

function fail(error: unknown, message = text.failed): void {
  console.error(error);
  cover.classList.remove("gone");
  element("progress").hidden = true;
  status.textContent = message;
}

async function start(): Promise<void> {
  document.documentElement.lang = text.lang;
  if (!document.createElement("canvas").getContext("webgl2")) return fail("no WebGL 2", text.unsupported);
  const name = query.get("scene");
  if (!name) return choosePlace(await json("scenes/index.json"));
  status.textContent = text.opening;
  await open(name);
}

start().catch(fail);
