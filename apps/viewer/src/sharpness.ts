/** How sharp to draw. Every splat covers many pixels, so what a phone can afford depends more on them than on the place. */

const STILL_MS = 120;
const STILL = 2e-4; // metres or radians from one frame to the next that nobody can see
const WINDOW_MS = 1500;
const [PLENTY, SHORT] = [52, 33]; // frames per second
const [LEAST, STEP] = [1.25, 0.25];

/**
 * While the view moves, as many pixels as the phone draws well. And all that the screen has as soon as it stops, which is
 * when people look at things: there is time then, because one picture is enough.
 */
export class Sharpness {
  still = false;
  private moving: number;
  private most: number;
  private movedAt = -Infinity;
  private pose: number[] = [];
  private spent = 0;
  private frames = 0;
  private readonly full: number;
  private readonly adapts: boolean;

  /** Starts with `moving` pixels for each one of the page, and never goes over `full`. */
  constructor(moving: number, full: number, adapts: boolean) {
    [this.moving, this.most, this.full, this.adapts] = [moving, full, full, adapts];
  }

  /** The pixel ratio for a frame that comes `gap` ms after the last one, with the camera in this pose. */
  next(now: number, gap: number, pose: number[]): number {
    const moved = pose.length !== this.pose.length || pose.some((value, i) => Math.abs(value - this.pose[i]!) > STILL);
    this.pose = pose;
    if (moved) this.movedAt = now;
    const wasStill = this.still;
    this.still = now - this.movedAt >= STILL_MS;
    if (this.still) return this.full;
    // The first one after standing still was drawn with more pixels, and a very long one is the phone doing something else.
    if (this.adapts && !wasStill && gap < 250) this.judge(gap);
    return this.moving;
  }

  private judge(gap: number): void {
    this.spent += gap;
    this.frames += 1;
    if (this.spent < WINDOW_MS) return;
    const rate = (1000 * this.frames) / this.spent;
    [this.spent, this.frames] = [0, 0];
    if (rate < SHORT && this.moving > LEAST) {
      this.moving = Math.max(LEAST, this.moving - STEP);
      this.most = this.moving; // it does not try again what was too much
    } else if (rate > PLENTY) this.moving = Math.min(this.most, this.moving + STEP);
  }
}
