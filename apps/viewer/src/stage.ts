/** Draws a place. The heavy half of the page: it downloads while the place does. */
import { SparkRenderer, SplatFileType, SplatMesh } from "@sparkjsdev/spark";
import * as THREE from "three";

import { connect } from "./controls.ts";
import { element } from "./dom.ts";
import { tiltRange, verticalAngle } from "./lens.ts";
import { summarize } from "./meter.ts";
import { download, finerVariant, type Place, type Variant } from "./place.ts";
import { Sharpness } from "./sharpness.ts";
import { FADE, Visitor } from "./visitor.ts";
import { buildWalk } from "./walk.ts";

const PHONE_SPLATS = 350_000; // what a mid-range phone draws well
const SMOOTH_FPS = 50; // above it there is room for more detail than that
const TRIAL_SECONDS = 4;
const STILL_FRAMES = 12; // enough for the splats to be sorted for the last view

export interface Visit {
  place: Place;
  variant: Variant;
  bytes: Promise<Uint8Array>;
  query: URLSearchParams;
  touch: boolean;
  onEntered: () => void;
  onLost: (error: Error) => void;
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

async function mesh(variant: Variant, fileBytes: Uint8Array): Promise<SplatMesh> {
  const fileType = variant.format === "sog" ? SplatFileType.PCSOGSZIP : SplatFileType.SPZ;
  const splats = new SplatMesh({ fileBytes, fileType });
  await splats.initialized;
  return splats;
}

export async function enter({ place, variant, bytes, query, touch, onEntered, onLost }: Visit): Promise<void> {
  const canvas = element<HTMLCanvasElement>("view");
  const numberFrom = (key: string, fallback: number): number => Number(query.get(key)) || fallback;
  const pixelRatio = Math.min(devicePixelRatio, numberFrom("dpr", touch ? 1.5 : 2));
  const fixed = !touch || query.has("dpr") || query.has("measure");
  const sharpness = new Sharpness(pixelRatio, fixed ? pixelRatio : Math.min(devicePixelRatio, 3), !fixed);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: "high-performance" });
  renderer.setPixelRatio(pixelRatio);
  const scene = new THREE.Scene();
  scene.background = backdrop(place.backdrop);
  const visitor = new Visitor(buildWalk(place.frames), place.roamRadius);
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
  let same = 0; // frames drawn since anything changed
  addEventListener("resize", () => {
    fit();
    same = 0;
  });
  // A browser may throw away what was drawn while it was out of sight.
  document.addEventListener("visibilitychange", () => (same = 0));

  // As Brush draws while it trains: in order of depth, and with every splat a third of a pixel wider. Spark's own way, by
  // distance and making small splats fainter instead, looks up to 2 dB worse and loses a tenth of the detail.
  const reach = Math.sqrt(numberFrom("spread", touch ? 5 : 8)); // how far from its middle each splat is drawn
  const fullReach = fixed ? reach : Math.sqrt(8);
  const spark = new SparkRenderer({ renderer, sortRadial: false, maxStdDev: reach, preBlurAmount: 0.3, blurAmount: 0 });
  scene.add(spark);
  let splats = await mesh(variant, await bytes);
  const loadedAt = performance.now();
  scene.add(splats);

  const seconds = numberFrom("measure", 0);
  const gaps: number[] = [];
  let [last, shown, shownAt] = [performance.now(), 0, 0];
  const asked = Boolean(seconds || query.get("splats"));
  let [drawn, settledAt, counting, tried] = [variant, 0, false, touch || asked];

  const finish = async (): Promise<void> => {
    renderer.setAnimationLoop(null);
    const rate = summarize(gaps);
    const box = splats.getBoundingBox();
    const bounds = [...box.min.toArray(), ...box.max.toArray()].map((value) => Math.round(value * 100) / 100);
    const result = {
      scene: query.get("scene"), file: variant.file, format: variant.format, splats: splats.splats?.getNumSplats() ?? 0,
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

  /** Bring in a more detailed version behind the scenes. If anything goes wrong, the one on show stays. */
  const sharpen = async (most?: number): Promise<void> => {
    const finer = finerVariant(place, drawn, most);
    if (!finer) return;
    try {
      const detailed = await mesh(finer, await download(finer));
      scene.add(detailed);
      same = -STILL_FRAMES; // both of them have to be drawn for a while
      await new Promise((resolve) => setTimeout(resolve, 250)); // drawn and sorted before the other one leaves
      scene.remove(splats);
      splats.dispose();
      [splats, drawn, same] = [detailed, finer, 0];
      document.documentElement.dataset["splats"] = String(finer.splats);
    } catch (error) {
      console.warn("the detailed version did not load", error);
    }
  };

  canvas.addEventListener("webglcontextlost", () => onLost(new Error("the graphics context was lost")));
  renderer.setAnimationLoop((now) => {
    const gap = now - last;
    last = now;
    visitor.step(Math.min(gap / 1000, 0.1));
    if (visitor.leaving !== canvas.classList.contains("leaving")) {
      canvas.style.transitionDuration = `${FADE}s`;
      canvas.classList.toggle("leaving", visitor.leaving);
    }
    camera.position.set(...visitor.position);
    camera.rotation.set(visitor.pitch, visitor.yaw, 0);
    const ratio = sharpness.next(now, gap, [...visitor.position, visitor.yaw, visitor.pitch]);
    if (ratio !== renderer.getPixelRatio()) {
      renderer.setPixelRatio(ratio);
      same = 0;
    }
    spark.maxStdDev = sharpness.still ? fullReach : reach;
    same = sharpness.still ? same + 1 : Math.min(same, 0);
    // Nothing moves and it is already drawn: the phone rests. While it is being measured it goes on.
    if (same <= STILL_FRAMES || !tried || seconds) renderer.render(scene, camera);

    // Splats are sorted off the main thread, so the first frames may still be empty.
    if (++shown === 4) {
      shownAt = performance.now();
      canvas.classList.add("ready");
      onEntered();
      connect(canvas, visitor, camera);
      if (seconds || !matchMedia("(prefers-reduced-motion: reduce)").matches) element("tour").click();
      Object.assign(document.documentElement.dataset, { ready: "yes", splats: String(drawn.splats) });
      if (asked) settledAt = shownAt;
      else void sharpen(PHONE_SPLATS).then(() => (settledAt = performance.now()));
    }
    if (!settledAt || (tried && !seconds)) return;
    const elapsed = now - settledAt;
    if (elapsed > 2000 && document.visibilityState === "visible") {
      if (counting) gaps.push(gap);
      counting = true;
    }
    if (seconds) {
      if (elapsed > 2000 + seconds * 1000) void finish();
    } else if (elapsed > 2000 + TRIAL_SECONDS * 1000) {
      tried = true;
      if (summarize(gaps).fps >= numberFrom("smooth", SMOOTH_FPS)) void sharpen();
    }
  });
}
