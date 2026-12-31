import type { Frame } from "./walk.ts";

export interface Variant {
  file: string;
  format: string;
  splats: number;
  bytes: number;
  url: string;
}
export interface Place {
  title: string;
  fovY: number;
  aspect: number;
  /** Average colours of the top and the bottom of the recording, shown where nothing was recorded. */
  backdrop: [string, string];
  roamRadius: number;
  /** Whom to thank when somebody else took the pictures. */
  credits?: { text: string; link: string }[];
  frames: Frame[];
  variants: Variant[];
}

/** The link was wrong, or its owner closed it. Nothing on this side can fix it. */
export class ClosedLink extends Error {}

const WAITS = [800, 2500];

/** Mobile connections come and go: a cut is worth a second try, a clear no is not. */
export async function patiently<T>(attempt: () => Promise<T>, waits = WAITS): Promise<T> {
  for (const wait of waits) {
    try {
      return await attempt();
    } catch (error) {
      if (error instanceof ClosedLink) throw error;
      await new Promise((resolve) => setTimeout(resolve, wait));
    }
  }
  return attempt();
}

async function json<T>(url: string, headers: HeadersInit = {}): Promise<T> {
  const response = await fetch(url, { cache: "no-store", headers });
  if (response.status === 404 || response.status === 401) throw new ClosedLink(`${response.status}`);
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return (await response.json()) as T;
}

/** The token goes in a header: an address would leave it in logs along the way. */
export const fromLink = (token: string): Promise<Place> =>
  patiently(() => json<Place>("/api/scene", { Authorization: `Bearer ${token}` }));

/** Scenes built on this computer and served by `dentro serve`. */
export async function fromFolder(name: string): Promise<Place> {
  const folder = `scenes/${encodeURIComponent(name)}`;
  const place = await json<Place>(`${folder}/scene.json`);
  for (const variant of place.variants) variant.url = `${folder}/${variant.file}`;
  return place;
}

export const listing = (): Promise<{ name: string; title: string }[]> => json("scenes/index.json");

/** The asked-for variant, or the smallest file: every visit starts light. */
export function firstVariant(place: Place, query: URLSearchParams): Variant {
  const [format, splats] = [query.get("format"), Number(query.get("splats"))];
  const fitting = place.variants.filter((v) => (!format || v.format === format) && (!splats || v.splats <= splats));
  const pool = fitting.length ? fitting : place.variants;
  const best = splats ? pool.toSorted((a, b) => b.splats - a.splats)[0] : pool.toSorted((a, b) => a.bytes - b.bytes)[0];
  if (!best) throw new Error("the scene has nothing to show");
  return best;
}

/** The most detailed one in the same format that has no more splats than this, if it adds something. */
export function finerVariant(place: Place, shown: Variant, most = Infinity): Variant | null {
  const finer = place.variants.filter((v) => v.format === shown.format && v.splats > shown.splats && v.splats <= most);
  return finer.toSorted((a, b) => b.splats - a.splats)[0] ?? null;
}

export function download(variant: Variant, onProgress: (share: number) => void = () => {}): Promise<Uint8Array> {
  return patiently(async () => {
    const response = await fetch(variant.url);
    if (!response.ok || !response.body) throw new Error(`${variant.file}: ${response.status}`);
    const bytes = new Uint8Array(variant.bytes);
    let have = 0;
    for await (const chunk of response.body) {
      if (have + chunk.length > bytes.length) throw new Error(`${variant.file} is larger than announced`);
      bytes.set(chunk, have);
      have += chunk.length;
      onProgress(have / bytes.length);
    }
    if (have !== bytes.length) throw new Error(`${variant.file} was cut`);
    return bytes;
  });
}
