import assert from "node:assert/strict";
import { test } from "node:test";

import { Visitor } from "../src/visitor.ts";
import { buildWalk, entrance, forward, isCut, keepInside, nearestStop, stroll, turn, viewAt, type Frame, type Quat, type Vec3 } from "../src/walk.ts";

const facing = (yaw: number, pitch = 0): Quat => {
  const [cy, sy, cp, sp] = [Math.cos(yaw / 2), Math.sin(yaw / 2), Math.cos(pitch / 2), Math.sin(pitch / 2)];
  return [cy * sp, sy * cp, -sy * sp, cy * cp];
};
const near = (actual: number, expected: number, slack = 1e-6): void =>
  assert.ok(Math.abs(actual - expected) <= slack, `${actual} is not within ${slack} of ${expected}`);

/** A lap facing the middle of the room, which passes through yaw = ±180°. */
const lap = (count = 80, radius = 1.6): Frame[] =>
  Array.from({ length: count }, (_, i) => {
    const a = (2 * Math.PI * i) / count;
    const p: Vec3 = [radius * Math.sin(a), 1.5, radius * Math.cos(a)];
    return { p, q: facing(a, -0.2) };
  });
const corridor = (metres: number): Frame[] =>
  Array.from({ length: 40 }, (_, i) => ({ p: [0, 1.4, (-metres * i) / 39], q: facing(0) }));

test("forward follows yaw and pitch", () => {
  const straight = forward(facing(0));
  near(straight[2], -1);
  const left = forward(facing(Math.PI / 2));
  near(left[0], -1);
  near(forward(facing(0.7, 0.3))[1], Math.sin(0.3));
});

test("a lap is closed and never jumps, not even across the ±180° line", () => {
  const walk = buildWalk(lap());
  assert.equal(walk.closed, true);
  let previous = viewAt(walk, 0);
  for (let s = 0.05; s < walk.length * 2.5; s += 0.05) {
    const view = viewAt(walk, s);
    assert.ok(Math.hypot(view.p[0] - previous.p[0], view.p[2] - previous.p[2]) < 0.12, `jump at ${s}`);
    assert.ok(Math.abs(turn(previous.yaw, view.yaw)) < 0.12, `spin at ${s}`);
    previous = view;
  }
});

test("smoothing keeps the visitor looking at the middle of the room", () => {
  const walk = buildWalk(lap());
  for (let s = 0; s < walk.length; s += 0.3) {
    const { p, yaw, pitch } = viewAt(walk, s);
    near(turn(Math.atan2(p[0], p[2]), yaw), 0, 0.03);
    near(pitch, -0.2, 0.03);
  }
});

test("an open walk turns back instead of teleporting", () => {
  const walk = buildWalk(corridor(6));
  assert.equal(walk.closed, false);
  near(viewAt(walk, walk.length + 1).p[2], viewAt(walk, walk.length - 1).p[2], 1e-6);
  near(viewAt(walk, 2 * walk.length).p[2], viewAt(walk, 0).p[2], 1e-6);
});

test("visitors stay near the walk and keep a sensible height", () => {
  const walk = buildWalk(corridor(6));
  const free = keepInside(walk, [0.3, 9, -3], 0.8);
  near(free[0], 0.3);
  near(free[1], 1.4, 0.01);
  const pushed = keepInside(walk, [5, 1.4, -3], 0.8);
  near(pushed[0], 0.8, 0.01);
  const past = keepInside(walk, [0, 1.4, -50], 0.8);
  assert.ok(past[2] > -7);
});

test("two laps at different heights settle on the higher one", () => {
  const low = lap().map((frame): Frame => ({ ...frame, p: [frame.p[0], 1, frame.p[2]] }));
  near(keepInside(buildWalk([...lap(), ...low]), [1.6, 0, 0], 0.8)[1], 1.5, 0.1);
});

test("a tour strolls along a corridor and slows down to turn a corner", () => {
  near(stroll(buildWalk(corridor(6)), 1, 0.1), 1.045, 1e-9);
  const corner = Array.from({ length: 60 }, (_, i): Frame => ({ p: [0, 1.4, -i / 20], q: facing(i < 30 ? 0 : 2.5) }));
  const walk = buildWalk(corner);
  let [along, slowest] = [0, Infinity];
  while (along < walk.length) {
    const next = stroll(walk, along, 1 / 30);
    const turned = Math.abs(turn(viewAt(walk, along).yaw, viewAt(walk, next).yaw)) * 30;
    assert.ok(turned < 0.7, `turns at ${turned} radians per second`);
    assert.ok(next > along, "it never gets stuck");
    [slowest, along] = [Math.min(slowest, (next - along) * 30), next];
  }
  assert.ok(slowest < 0.2);
  assert.equal(stroll(walk, 1, 0), 1);
});

test("visitors enter where most of the place is ahead", () => {
  const ahead = buildWalk(corridor(6));
  assert.equal(entrance(ahead), 0);
  const backwards = buildWalk(corridor(6).map((frame) => ({ ...frame, q: facing(Math.PI) })));
  assert.ok(entrance(backwards) > backwards.stops.length - 3);
  const floor = corridor(6).map((frame, i): Frame => ({ ...frame, q: facing(0, i < 20 ? -1.2 : 0) }));
  assert.ok(viewAt(buildWalk(floor), entrance(buildWalk(floor)) * 0.05).pitch > -0.45, "not staring at the floor");
});

test("a tour resumes on the lap that looks the same way", () => {
  const back = corridor(6).toReversed().map((frame): Frame => ({ ...frame, q: facing(Math.PI) }));
  const walk = buildWalk([...corridor(6), ...back]);
  for (const yaw of [0, Math.PI]) near(turn(walk.stops[nearestStop(walk, [0, 1.4, -3], yaw)]!.yaw, yaw), 0, 0.2);
});

test("a phone that never moved is still a place to stand", () => {
  const walk = buildWalk([{ p: [1, 1.5, 2], q: facing(0.4) }]);
  assert.equal(entrance(walk), 0);
  assert.equal(stroll(walk, 0, 1), 0.45);
  assert.deepEqual(viewAt(walk, 3).p, [1, 1.5, 2]);
  assert.throws(() => buildWalk([]));
});

test("where pictures were lost, the tour cuts instead of going through things", () => {
  const far = corridor(3).map((frame, i): Frame => ({ p: [4, 1.4, frame.p[2]], q: facing(2), ...(i === 0 && { lost: true }) }));
  const walk = buildWalk([...corridor(3), ...far]);
  assert.equal(walk.cuts.length, 1);
  assert.equal(walk.closed, false);
  assert.ok(walk.stops.every((stop) => stop.p[0] === 0 || stop.p[0] === 4), "nobody can stand where nothing was seen");

  const visitor = new Visitor(walk, 0.8);
  [visitor.position, visitor.yaw] = [[0, 1.4, -2], 0];
  visitor.startTour();
  let [waited, cuts] = [0, 0];
  for (let s = 0; s < 20; s += 1 / 30) {
    const before = visitor.position[0];
    visitor.step(1 / 30);
    assert.ok(visitor.position[0] === 0 || visitor.position[0] === 4, `in the middle of nowhere at ${s}`);
    if (visitor.leaving) waited += 1 / 30;
    if (visitor.position[0] === before) continue;
    cuts += 1;
    near(turn(visitor.yaw, visitor.position[0] === 4 ? 2 : 0), 0, 0.01);
    assert.ok(waited > 0.2 && !visitor.leaving, "it cuts once nothing can be seen");
  }
  assert.ok(cuts > 0);
  const edge = walk.cuts[0]! * walk.spacing;
  assert.ok(isCut(walk, edge - 0.1, edge + 0.1) && isCut(walk, 2 * walk.length - edge - 0.1, 2 * walk.length - edge + 0.1));
});

test("a picture lost on the way needs no cut if the next one is close", () => {
  const frames = corridor(6).map((frame, i): Frame => (i === 20 ? { ...frame, lost: true } : frame));
  assert.deepEqual(buildWalk(frames).cuts, []);
});
