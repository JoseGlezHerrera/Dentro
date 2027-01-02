import { MathUtils } from "three";

import { bestOf, entrance, isCut, keepInside, nearestStop, stroll, turn, viewAt, type Vec3, type Walk } from "./walk.ts";

const WALK_SPEED = 1.0; // metres per second
const EASING = 5; // per second
export const FADE = 0.3; // seconds that the view takes to go before a cut

/** Somebody inside a place: where they are, where they look, and where they may go. */
export class Visitor {
  position: Vec3;
  yaw: number;
  pitch: number;
  touring = false;
  walking = 0;
  tilt: [number, number] = [-1.2, 1.2];
  strafing = 0;
  /** The tour is about to cut to somewhere else, and the view should go. */
  leaving = false;
  private left = 0;
  private along = 0;
  private aim: { yaw: number; pitch: number };
  private readonly walk: Walk;
  private readonly tour: Walk;
  private readonly radius: number;

  constructor(walk: Walk, radius: number) {
    this.walk = walk;
    this.tour = bestOf(walk);
    this.radius = radius;
    const start = viewAt(this.tour, entrance(this.tour) * walk.spacing);
    this.position = [...start.p];
    [this.yaw, this.pitch] = [start.yaw, start.pitch];
    this.aim = { yaw: this.yaw, pitch: this.pitch };
  }

  startTour(): void {
    this.along = nearestStop(this.tour, this.position, this.yaw) * this.tour.spacing;
    this.touring = true;
  }

  look(dYaw: number, dPitch: number): void {
    this.touring = false;
    this.aim.yaw += dYaw;
    this.aim.pitch = MathUtils.clamp(this.aim.pitch + dPitch, ...this.tilt);
  }

  step(seconds: number): void {
    const ease = 1 - Math.exp(-EASING * seconds);
    let goal = this.position;
    const next = this.touring ? stroll(this.tour, this.along, seconds) : this.along;
    this.leaving = this.touring && isCut(this.tour, this.along, next);
    this.left = this.leaving ? this.left + seconds : 0;
    if (this.leaving && this.left < FADE) return;
    if (this.leaving) {
      const view = viewAt(this.tour, next);
      [this.position, this.yaw, this.pitch] = [[...view.p], view.yaw, view.pitch];
      [this.leaving, this.left] = [false, 0];
    }
    if (this.touring) {
      this.along = next;
      const view = viewAt(this.tour, this.along);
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
