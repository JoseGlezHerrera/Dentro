import assert from "node:assert/strict";
import { test } from "node:test";

import { Sharpness } from "../src/sharpness.ts";

/** Draws for some seconds on a phone that takes `cost` ms for each frame, walking or not. */
function draw(sharpness: Sharpness, seconds: number, cost: (ratio: number) => number, walking = true): number {
  let [now, ratio, x] = [clock, last, place];
  for (const end = now + seconds * 1000; now < end;) {
    const gap = Math.max(16.7, cost(ratio));
    now += gap;
    if (walking) x += 0.01;
    ratio = sharpness.next(now, gap, [x, 0, 0]);
  }
  [clock, last, place] = [now, ratio, x];
  return ratio;
}
let [clock, last, place] = [0, 1.5, 0];
const midRange = (ratio: number): number => 10 * ratio ** 2; // 44 fps at 1.5, and 13 at 2.8

test("everything the screen has when nobody moves, and back at the first step", () => {
  const sharpness = new Sharpness(1.5, 2.8, true);
  assert.equal(draw(sharpness, 3, midRange), 1.5);
  assert.equal(draw(sharpness, 1, midRange, false), 2.8);
  assert.equal(sharpness.still, true);
  place += 0.01;
  assert.equal(sharpness.next(clock + 16, 16, [place, 0, 0]), 1.5);
  assert.equal(sharpness.still, false);
});

test("a good phone is given more pixels, and a slow one fewer", () => {
  assert.equal(draw(new Sharpness(1.5, 2.8, true), 15, () => 8), 2.8);
  assert.equal(draw(new Sharpness(1.5, 2.8, true), 15, () => 40), 1.25);
});

test("it settles, instead of going back and forth", () => {
  const sharpness = new Sharpness(1.5, 3, true);
  const wall = (ratio: number): number => (ratio >= 2 ? 35 : 10);
  draw(sharpness, 15, wall);
  const settled = last;
  assert.equal(settled, 1.75);
  for (let i = 0; i < 20; i++) assert.equal(draw(sharpness, 1, wall), settled);
});

test("a computer keeps the same all the time", () => {
  const sharpness = new Sharpness(2, 2, false);
  assert.equal(draw(sharpness, 5, () => 60), 2);
  assert.equal(draw(sharpness, 1, () => 60, false), 2);
});
