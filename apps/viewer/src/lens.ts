/** How much of the recording fits on this screen, and how far a visitor may look up and down. */

import { forward, type Frame } from "./walk.ts";

const RADIANS = Math.PI / 180;
const NARROWEST = 0.6; // screens taller than this would need an angle nobody recorded
const WIDEST = 80;
const LEEWAY = 8; // degrees past the recorded tilt that still look fine

/**
 * Vertical angle for a screen, in degrees. The short side of the screen shows what the
 * recording saw on its own short side, whichever way the phone was held.
 */
export function verticalAngle(recorded: { fovY: number; aspect: number }, screenAspect: number): number {
  const short = Math.tan((recorded.fovY * RADIANS) / 2) * Math.min(1, recorded.aspect);
  const vertical = screenAspect >= 1 ? short : short / Math.max(screenAspect, NARROWEST);
  return Math.min(WIDEST, (2 * Math.atan(vertical)) / RADIANS);
}

/** Lowest and highest tilt, in radians, that keep the screen over recorded ground. */
export function tiltRange(frames: Frame[], recordedAngle: number, screenAngle: number): [number, number] {
  const tilts = frames.map((frame) => Math.asin(Math.max(-1, Math.min(1, forward(frame.q)[1]))));
  const spare = (LEEWAY + Math.max(0, (recordedAngle - screenAngle) / 2)) * RADIANS;
  return [Math.min(...tilts) - spare, Math.max(...tilts) + spare];
}
