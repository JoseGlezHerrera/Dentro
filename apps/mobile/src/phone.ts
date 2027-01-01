/** What the Android app adds to these pages. In a browser there is none of it, and none of it is downloaded. */
import type { Recording } from "dentro-capture";

import type { Sending } from "./upload.ts";

export type { Recording };

export interface Phone {
  /** Where the service is. Inside the app, the pages do not come from there. */
  site: string;
  fetch(url: string, request: { method: string; headers: Record<string, string>; body: string | null }): Promise<Response>;

  /** Opens the camera, or the videos of this phone. Null if they come back without any. The new one is `instead` of another. */
  record(instead: Recording | null): Promise<Recording | null>;
  pick(instead: Recording | null): Promise<Recording | null>;
  /** The newest recording that was never sent, even if the app was closed since. */
  kept(): Promise<Recording | null>;
  discard(recording: Recording): Promise<void>;
  /** Leaves a copy where they keep their own videos: the app deletes its own. */
  save(recording: Recording): Promise<void>;

  /** Whether sending now may cost them money. */
  metered(): Promise<boolean>;
  /** Sends it, even with the app closed, and tells them when the place is ready. */
  send(recording: Recording, key: string, title: string, wifi: boolean): Promise<Sending>;
  sendingOf(key: string): Sending | undefined;
  /** Whether they let the app notify them. They can say no, or change it in the settings. */
  tells(): Promise<boolean>;
  /** They know how it ended: there is no need to tell them. If it `failed`, the recording goes back to the form. */
  forget(key: string, failed: boolean): Promise<void>;
  share(text: string): Promise<void>;
}

export let phone: Phone | undefined;

/** Before anything is shown: the pages are not the same with it. */
export async function findPhone(): Promise<void> {
  if ("Capacitor" in window) phone = await (await import("./android.ts")).connect();
}

/** For the tests, which have no phone. */
export function pretend(fake: Phone | undefined): void {
  phone = fake;
}

/** The address of the service, as other people have to see it. */
export const site = (): string => phone?.site ?? location.origin;
