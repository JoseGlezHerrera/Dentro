/** The places this browser knows. There are no accounts: each one is a key. */
import { reactive } from "vue";

import { keep, recall } from "./memory.ts";
import { site } from "./phone.ts";

export interface Known {
  key: string;
  title: string;
}

const KEY = /^[\w-]{40,60}$/;

function read(): Known[] {
  try {
    const found: unknown = JSON.parse(recall("places") ?? "[]");
    return Array.isArray(found) ? found.filter((p): p is Known => KEY.test(p?.key) && typeof p.title === "string") : [];
  } catch {
    return [];
  }
}

export const known = reactive<Known[]>(read());

const save = (): void => keep("places", JSON.stringify(known));

export function remember(key: string, title: string): void {
  const place = known.find((p) => p.key === key);
  if (place?.title === title) return;
  if (place) place.title = title;
  else known.unshift({ key, title });
  save();
}

export function forget(key: string): void {
  const index = known.findIndex((p) => p.key === key);
  if (index >= 0) known.splice(index, 1);
  save();
}

export const isKey = (text: string): boolean => KEY.test(text);

/** Where the owner of a place goes. The key travels after the #, which browsers never send anywhere. */
export const homeOf = (key: string): string => `${site()}/sitio#${key}`;
export const doorOf = (token: string): string => `${site()}/e/#${token}`;
