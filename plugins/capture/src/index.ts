import { registerPlugin } from "@capacitor/core";

/** What could spoil a recording, when it happened for a good part of it. */
export type Doubt = "fast" | "dark" | "bare";

/** A video on this phone, ready to be sent. */
export interface Recording {
  path: string;
  /** When it was recorded, in milliseconds since 1970. */
  at: number;
  seconds: number;
  bytes: number;
  width: number;
  height: number;
  doubt?: Doubt;
  /** A copy of a video that the person already had. */
  picked: boolean;
  /** A small picture of it, as an address that an image takes. */
  poster?: string;
}

export interface CapturePlugin {
  /** Opens the camera. Gives nothing back if the person leaves without recording. A new one is made `instead` of another. */
  record(options: { lang: string; instead?: string | undefined }): Promise<{ recording?: Recording }>;
  /** Lets the person choose a video they already have, and copies it. Gives nothing back if they do not. */
  pick(options: { instead?: string | undefined }): Promise<{ recording?: Recording }>;
  /** The newest recording that has not been sent or thrown away, even if the app was closed in between. */
  kept(): Promise<{ recording?: Recording }>;
  discard(options: { path: string }): Promise<void>;
  /** Leaves a copy in the gallery. Android asks for no permission for it from version 10 on, and before that it fails. */
  save(options: { path: string }): Promise<void>;
}

export const Capture = registerPlugin<CapturePlugin>("Capture");
