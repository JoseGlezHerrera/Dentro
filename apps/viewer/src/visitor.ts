import { MathUtils } from "three";

import { entrance, keepInside, nearestStop, stroll, turn, viewAt, type Vec3, type Walk } from "./walk.ts";

const WALK_SPEED = 1.0; // metres per second
const EASING = 5; // per second

/** Somebody inside a place: where they are, where they look, and where they may go. */
export class Visitor {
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
    this.aim.pitch = MathUtils.clamp(this.aim.pitch + dPitch, ...this.tilt);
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
