import { MathUtils, type PerspectiveCamera } from "three";

import { element } from "./dom.ts";
import { text } from "./i18n.ts";
import type { Visitor } from "./visitor.ts";

/** Fingers, mouse and keyboard. */
export function connect(canvas: HTMLCanvasElement, visitor: Visitor, camera: PerspectiveCamera): void {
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
    const perPixel = MathUtils.degToRad(camera.fov) / canvas.clientHeight;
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
