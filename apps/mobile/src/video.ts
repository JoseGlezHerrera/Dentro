/** A first look at the video on the phone, so nobody waits for an upload to hear bad news. */
import type { Problem } from "./api.ts";

export interface Shape {
  seconds: number;
  width: number;
  height: number;
}

export const LIMITS = { bytes: 1_500_000_000, shortest: 10, longest: 300, side: 480 };
const TYPES = /\.(mp4|mov|m4v|3gp)$/i;

/** What the browser can tell about it, or null: some browsers cannot open the videos of some phones. */
export function look(file: File, patience = 6000): Promise<Shape | null> {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    const url = URL.createObjectURL(file);
    const done = (shape: Shape | null): void => {
      clearTimeout(timer);
      URL.revokeObjectURL(url);
      video.removeAttribute("src");
      resolve(shape);
    };
    const timer = setTimeout(() => done(null), patience);
    video.preload = "metadata";
    video.muted = true;
    video.onerror = () => done(null);
    video.onloadedmetadata = () => {
      const { duration: seconds, videoWidth: width, videoHeight: height } = video;
      done(Number.isFinite(seconds) && width ? { seconds, width, height } : null);
    };
    video.src = url;
  });
}

/** Why this video would not work, in the same words the worker uses. */
export function judge(file: Pick<File, "name" | "size" | "type">, shape: Shape | null): Problem | null {
  if (!file.type.startsWith("video/") && !TYPES.test(file.name)) return { code: "not_a_video" };
  if (file.size > LIMITS.bytes) return { code: "too_heavy", most: LIMITS.bytes };
  if (!shape) return null;
  if (shape.seconds < LIMITS.shortest) return { code: "too_short", seconds: Math.round(shape.seconds) };
  if (shape.seconds > LIMITS.longest) return { code: "too_long", seconds: Math.round(shape.seconds) };
  if (Math.min(shape.width, shape.height) < LIMITS.side) return { code: "too_small", width: shape.width, height: shape.height };
  return null;
}
