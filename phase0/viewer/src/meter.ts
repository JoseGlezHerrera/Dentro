/** Frame-rate figures worth comparing between phones. */

export interface Rate {
  frames: number;
  seconds: number;
  fps: number;
  /** Rate during the slowest 5 % of frames: what a stutter feels like. */
  fpsSlowest: number;
  /** Frames that took longer than 50 ms. */
  stutters: number;
}

export function summarize(gaps: number[]): Rate {
  const total = gaps.reduce((sum, gap) => sum + gap, 0);
  if (gaps.length === 0 || total === 0) return { frames: 0, seconds: 0, fps: 0, fpsSlowest: 0, stutters: 0 };
  const worst = gaps.toSorted((a, b) => b - a).slice(0, Math.max(1, Math.round(gaps.length * 0.05)));
  const round = (value: number): number => Math.round(value * 10) / 10;
  return {
    frames: gaps.length,
    seconds: round(total / 1000),
    fps: round((1000 * gaps.length) / total),
    fpsSlowest: round((1000 * worst.length) / worst.reduce((sum, gap) => sum + gap, 0)),
    stutters: gaps.filter((gap) => gap > 50).length,
  };
}
