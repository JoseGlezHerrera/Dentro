/** The recorded walk, smoothed into something pleasant to follow. World is Y-up, in metres. */

export type Vec3 = [number, number, number];
export type Quat = [number, number, number, number];

export interface Frame {
  p: Vec3;
  q: Quat;
  /** The pictures taken right before this one found no place, so nobody knows what there is on the way here. */
  lost?: boolean;
  /** What is seen from here did not come out well. Visitors may go and look, but a tour does not take them. */
  poor?: boolean;
}

export interface Stop {
  p: Vec3;
  yaw: number;
  pitch: number;
  poor?: boolean;
}

export interface Walk {
  stops: Stop[];
  spacing: number;
  length: number;
  /** The walk ends where it began, so it can be repeated without turning back. */
  closed: boolean;
  /** The stops that do not follow from the one before. A tour cuts to them, as films do. */
  cuts: number[];
  /** A comfortable height to stand at. */
  eyeHeight: number;
}

const SPACING = 0.05;
const SMOOTHING_FRAMES = 2; // pictures. More would cut the corners, and a view looks worse the further it is from the recorded ones
const MAX_LOOP_GAP = 1.2;
const NEAR_VIEW = 0.6; // metres between two views, with each radian counting for half a metre, that need no cut
const TOUR_SPEED = 0.45; // metres per second
const TOUR_TURN = 0.45; // radians per second; faster makes people dizzy
const FLOOR = -0.7; // radians, 40 degrees: a view tilted further down than this shows little more than the floor
const SHORTEST = 4; // seconds: a tour neither leaves out less than this nor shows less than this between two cuts
const LEAST_SHOWN = 0.33; // share of its time that a tour has to keep, or it leaves out less
const IN_SIGHT = 0.9; // cosine of the angle around the middle of the view

const mix = (a: number, b: number, t: number): number => a + (b - a) * t;
const flatDistance = (a: Vec3, b: Vec3): number => Math.hypot(a[0] - b[0], a[2] - b[2]);
const distance = (a: Vec3, b: Vec3): number => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

/** Where a camera with this orientation looks: its -Z axis. */
export function forward([x, y, z, w]: Quat): Vec3 {
  return [-2 * (x * z + w * y), -2 * (y * z - w * x), -(1 - 2 * (x * x + y * y))];
}

/** Shortest turn from one angle to another. */
export function turn(from: number, to: number): number {
  return Math.atan2(Math.sin(to - from), Math.cos(to - from));
}

function percentile(values: number[], share: number): number {
  const sorted = values.toSorted((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.floor(share * sorted.length))] ?? 0;
}

function smooth(values: Vec3[], closed: boolean): Vec3[] {
  const reach = SMOOTHING_FRAMES * 3;
  return values.map((_, i) => {
    const sum: Vec3 = [0, 0, 0];
    let total = 0;
    for (let offset = -reach; offset <= reach; offset++) {
      let j = i + offset;
      if (closed) j = (j + values.length * reach) % values.length;
      const value = values[j];
      if (!value) continue;
      const weight = Math.exp(-0.5 * (offset / SMOOTHING_FRAMES) ** 2);
      for (let axis = 0; axis < 3; axis++) sum[axis]! += weight * value[axis]!;
      total += weight;
    }
    return [sum[0] / total, sum[1] / total, sum[2] / total];
  });
}

export function buildWalk(frames: Frame[]): Walk {
  if (frames.length === 0) throw new Error("a walk needs at least one camera");
  const raw = frames.map((frame) => frame.p);
  let travelled = 0;
  for (let i = 1; i < raw.length; i++) travelled += distance(raw[i - 1]!, raw[i]!);
  const gap = flatDistance(raw[0]!, raw.at(-1)!);
  const looks = frames.map((frame) => forward(frame.q));
  const starts = frames.flatMap((frame, i) => {
    if (!frame.lost || i === 0) return [];
    const [a, b] = [looks[i - 1]!, looks[i]!];
    const turned = Math.acos(Math.min(1, Math.max(-1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2])));
    return distance(raw[i - 1]!, raw[i]!) + turned / 2 > NEAR_VIEW ? [i] : [];
  });
  const closed = frames.length > 8 && gap < MAX_LOOP_GAP && travelled > 4 * gap && starts.length === 0;

  const stops: Stop[] = [];
  const cuts: number[] = [];
  for (const [i, start] of [0, ...starts].entries()) {
    if (i > 0) cuts.push(stops.length);
    const end = starts[i];
    stops.push(...follow(frames.slice(start, end), looks.slice(start, end), closed));
  }
  return {
    stops,
    spacing: SPACING,
    length: (stops.length - 1) * SPACING,
    closed,
    cuts,
    eyeHeight: percentile(stops.map((stop) => stop.p[1]), 0.7),
  };
}

/** Evenly spaced stops along a stretch of the walk. */
function follow(frames: Frame[], looks: Vec3[], closed: boolean): Stop[] {
  const points = smooth(frames.map((frame) => frame.p), closed);
  const views = smooth(looks, closed);
  if (closed) {
    points.push(points[0]!);
    views.push(views[0]!);
  }

  const stops: Stop[] = [];
  let carried = 0;
  const add = (p: Vec3, view: Vec3, { poor }: Frame): void => {
    const size = Math.hypot(...view) || 1;
    stops.push({ p, yaw: Math.atan2(-view[0], -view[2]), pitch: Math.asin(view[1] / size), ...(poor && { poor }) });
  };
  add(points[0]!, views[0]!, frames[0]!);
  for (let i = 1; i < points.length; i++) {
    const [a, b, va, vb] = [points[i - 1]!, points[i]!, views[i - 1]!, views[i]!];
    const step = distance(a, b);
    while (step > 0 && carried + SPACING <= step) {
      carried += SPACING;
      const t = carried / step;
      add(
        [mix(a[0], b[0], t), mix(a[1], b[1], t), mix(a[2], b[2], t)],
        [mix(va[0], vb[0], t), mix(va[1], vb[1], t), mix(va[2], vb[2], t)],
        frames[i % frames.length]!,
      );
    }
    carried -= step;
  }
  return stops;
}

/**
 * The part of the walk worth showing to somebody who only looks: without the floor, and without what came out badly.
 * If that is most of it, the floor comes back, and if it is still too much, everything.
 */
export function bestOf(walk: Walk): Walk {
  const good = walk.stops.map((stop) => !stop.poor);
  return only(walk, good.map((fine, i) => fine && walk.stops[i]!.pitch > FLOOR)) ?? only(walk, good) ?? walk;
}

/** The walk without the stretches that are not worth it, unless that leaves out nothing or too much. */
function only(walk: Walk, worth: boolean[]): Walk | undefined {
  // Somebody who turns in front of a wall hardly moves, so what counts is how long the tour would take.
  const reached = [0];
  for (let i = 1; i < walk.stops.length; i++) reached.push(reached[i - 1]! + secondsBetween(walk, i - 1, i));
  const lasts = (from: number, to: number): number => reached[Math.min(to, worth.length - 1)]! - reached[from]!;
  // First goes what would be over in a moment, and then whatever would be left out for a moment comes back.
  for (const kind of [true, false]) {
    for (const [from, to] of runs(worth, kind)) if (lasts(from, to) < SHORTEST) worth.fill(!kind, from, to);
  }
  const stops = walk.stops.filter((_, i) => worth[i]);
  const shown = runs(worth, true).reduce((sum, run) => sum + lasts(...run), 0);
  if (stops.length === walk.stops.length || shown < LEAST_SHOWN * reached.at(-1)!) return undefined;

  const cuts: number[] = [];
  let kept = 0;
  worth.forEach((shown, i) => {
    if (!shown) return;
    if (kept > 0 && (!worth[i - 1] || walk.cuts.includes(i))) cuts.push(kept);
    kept += 1;
  });
  const closed = walk.closed && worth[0]! && worth.at(-1)!;
  return { ...walk, stops, cuts, closed, length: (stops.length - 1) * walk.spacing };
}

/** How long a tour takes from one stop to the next. */
function secondsBetween({ stops, spacing, cuts }: Walk, from: number, to: number): number {
  const [a, b] = [stops[from]!, stops[to]!];
  if (cuts.includes(to)) return 0;
  return Math.max(spacing / TOUR_SPEED, Math.hypot(turn(a.yaw, b.yaw), b.pitch - a.pitch) / TOUR_TURN);
}

/** Where the values are this one without a break, as the first place and the one after the last. */
function runs(values: boolean[], kind: boolean): [number, number][] {
  const found: [number, number][] = [];
  values.forEach((value, i) => {
    if (value !== kind) return;
    const last = found.at(-1);
    if (last?.[1] === i) last[1] = i + 1;
    else found.push([i, i + 1]);
  });
  return found;
}

/** Between which stops somebody is after walking this many metres. Loops when closed, turns back when not. */
function between({ stops, length, spacing, closed }: Walk, metres: number): number {
  if (length === 0) return 0;
  let along = metres % (closed ? length : 2 * length);
  if (along < 0) along += closed ? length : 2 * length;
  if (along > length) along = 2 * length - along;
  return Math.min(along / spacing, stops.length - 1);
}

/** Whether there is a cut on the way from here to there. */
export function isCut(walk: Walk, from: number, to: number): boolean {
  const [a, b] = [between(walk, from), between(walk, to)];
  return walk.cuts.some((stop) => a < stop - 0.5 !== b < stop - 0.5);
}

/** The view after walking this many metres. */
export function viewAt(walk: Walk, metres: number): Stop {
  const { stops } = walk;
  if (stops.length === 1) return stops[0]!;
  const at = between(walk, metres);
  const i = Math.min(Math.floor(at), stops.length - 2);
  const [a, b] = [stops[i]!, stops[i + 1]!];
  const t = at - i;
  if (walk.cuts.includes(i + 1)) return t < 0.5 ? a : b;
  return {
    p: [mix(a.p[0], b.p[0], t), mix(a.p[1], b.p[1], t), mix(a.p[2], b.p[2], t)],
    yaw: a.yaw + turn(a.yaw, b.yaw) * t,
    pitch: mix(a.pitch, b.pitch, t),
  };
}

/** Where a tour gets to after this time: a stroll that slows down wherever the view turns. */
export function stroll(walk: Walk, metres: number, seconds: number): number {
  let stride = TOUR_SPEED * seconds;
  if (isCut(walk, metres, metres + stride)) return metres + stride;
  const now = viewAt(walk, metres);
  const allowed = TOUR_TURN * seconds;
  // Most of a turn may be at the beginning of the stride, so a shorter one is looked at again.
  for (let tries = 0; tries < 4; tries++) {
    const next = viewAt(walk, metres + stride);
    const turned = Math.hypot(turn(now.yaw, next.yaw), next.pitch - now.pitch);
    if (turned <= allowed) break;
    stride *= allowed / turned;
  }
  return metres + stride;
}

/** The stop to enter by: the one that has most of the walk ahead, and so shows most of the place. */
export function entrance({ stops }: Walk): number {
  const every = Math.ceil(stops.length / 300);
  const some = stops.filter((_, i) => i % every === 0);
  const ahead = some.map(({ p, yaw, pitch }) => {
    const view: Vec3 = [-Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch)];
    let seen = 0;
    for (const { p: other } of some) {
      const away = distance(p, other);
      const along = view[0] * (other[0] - p[0]) + view[1] * (other[1] - p[1]) + view[2] * (other[2] - p[2]);
      if (along > IN_SIGHT * away) seen += away;
    }
    return seen;
  });
  return ahead.indexOf(Math.max(...ahead)) * every;
}

/** The closest stop. With a yaw, one that also looks that way wins over another at the same spot. */
export function nearestStop(walk: Walk, p: Vec3, yaw?: number): number {
  let best = 0;
  let least = Infinity;
  walk.stops.forEach((stop, i) => {
    const d = flatDistance(stop.p, p) + (yaw === undefined ? 0 : 0.3 * Math.abs(turn(stop.yaw, yaw)));
    if (d < least) [least, best] = [d, i];
  });
  return best;
}

/** Keep a visitor where the capture holds up: within `radius` of the recorded walk. */
export function keepInside(walk: Walk, p: Vec3, radius: number): Vec3 {
  const near = walk.stops[nearestStop(walk, p)]!.p;
  const away = flatDistance(near, p);
  const pull = away > radius ? radius / away : 1;
  const x = near[0] + (p[0] - near[0]) * pull;
  const z = near[2] + (p[2] - near[2]) * pull;

  let [low, high] = [Infinity, -Infinity];
  for (const stop of walk.stops) {
    if (flatDistance(stop.p, [x, 0, z]) > radius + walk.spacing) continue;
    low = Math.min(low, stop.p[1]);
    high = Math.max(high, stop.p[1]);
  }
  return [x, Math.min(high, Math.max(low, walk.eyeHeight)), z];
}
