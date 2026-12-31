import type { Facts } from "./i18n.ts";
import { phone } from "./phone.ts";

export type Step = "frames" | "cameras" | "train" | "publish";
export interface Problem extends Facts {
  code: string;
}
export interface Link {
  id: string;
  token: string;
  created_at: string;
  expires_at: string | null;
}
export interface PlaceState {
  title: string;
  status: "uploading" | "queued" | "working" | "ready" | "failed";
  created_at: string;
  problem: Problem | null;
  links: Link[];
  ahead?: number;
  asleep?: boolean;
  step?: Step | null;
  share?: number | null;
}
export interface Plan {
  bytes: number;
  part_bytes: number;
  missing: { number: number; bytes: number; url: string }[];
}

export class ApiError extends Error {
  readonly code: string;
  readonly facts: Facts;
  constructor(code: string, facts: Facts = {}) {
    super(code);
    [this.code, this.facts] = [code, facts];
  }
}

/** The key goes in a header, never in the address. */
export async function ask<T>(method: string, path: string, key?: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (key) headers["Authorization"] = `Bearer ${key}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    const request = { method, headers, body: body === undefined ? null : JSON.stringify(body) };
    response = await (phone ? phone.fetch(`/api${path}`, request) : fetch(`/api${path}`, { ...request, cache: "no-store" }));
  } catch {
    throw new ApiError("offline");
  }
  if (response.ok) return (response.status === 204 ? undefined : await response.json()) as T;
  const { error, ...facts } = await response.json().catch(() => ({}));
  throw new ApiError(typeof error === "string" ? error : "strange", facts as Facts); // only the service answers with a word
}
