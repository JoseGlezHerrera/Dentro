import assert from "node:assert/strict";
import { test } from "node:test";

import { tiltRange, verticalAngle } from "../src/lens.ts";
import type { Frame } from "../src/walk.ts";

const PHONE = 0.589;
const horizontal = (vertical: number, aspect: number): number =>
  (Math.atan(Math.tan((vertical * Math.PI) / 360) * aspect) * 360) / Math.PI;
const near = (a: number, b: number): void => assert.ok(Math.abs(a - b) < 0.5, `${a} is not ${b}`);
const tilted = (degrees: number): Frame => {
  const half = (degrees * Math.PI) / 360;
  return { p: [0, 1.5, 0], q: [Math.sin(half), 0, 0, Math.cos(half)] };
};

test("a phone held upright never shows more than an upright recording saw", () => {
  const angle = verticalAngle({ fovY: 58, aspect: 9 / 16 }, PHONE);
  assert.ok(angle <= 58 && angle > 50, String(angle));
  assert.ok(horizontal(angle, PHONE) <= horizontal(58, 9 / 16) + 0.5);
});

test("how the phone was held does not change what a screen shows", () => {
  const upright = verticalAngle({ fovY: 58, aspect: 9 / 16 }, PHONE);
  const sideways = verticalAngle({ fovY: horizontal(58, 9 / 16), aspect: 16 / 9 }, PHONE);
  near(upright, sideways);
});

test("a wide screen shows the recording's short angle from top to bottom", () => {
  near(verticalAngle({ fovY: 58, aspect: 9 / 16 }, 1.78), horizontal(58, 9 / 16));
  near(verticalAngle({ fovY: 35, aspect: 16 / 9 }, 1.78), 35);
});

test("looking up and down stops a little past what was recorded", () => {
  const [low, high] = tiltRange([tilted(-40), tilted(-20)], 58, 58).map((angle) => (angle * 180) / Math.PI);
  near(low!, -48);
  near(high!, -12);
  const [lower] = tiltRange([tilted(-40)], 58, 38).map((angle) => (angle * 180) / Math.PI);
  near(lower!, -58);
});
