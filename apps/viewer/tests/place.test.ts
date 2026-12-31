import assert from "node:assert/strict";
import { afterEach, mock, test } from "node:test";

import { ClosedLink, download, finerVariant, firstVariant, fromLink, patiently, type Place, type Variant } from "../src/place.ts";

const variant = (file: string, splats: number, bytes: number): Variant => {
  return { file, format: file.split(".")[1]!, splats, bytes, url: `https://files.example/${file}?signature=x` };
};
const light = variant("80k.sog", 80_000, 1_000_000);
const good = variant("250k.sog", 250_000, 3_300_000);
const full = variant("1m.sog", 1_000_000, 13_200_000);
const spz = variant("250k.spz", 250_000, 5_000_000);
const place = { title: "A kitchen", variants: [full, spz, light, good] } as unknown as Place;
const query = (text = ""): URLSearchParams => new URLSearchParams(text);

const answer = (...replies: (() => Response | Promise<Response>)[]) => {
  const left = [...replies];
  return mock.method(globalThis, "fetch", async () => left.shift()!());
};
afterEach(() => mock.restoreAll());

test("everybody starts with the smallest file, unless the address asks for another", () => {
  assert.equal(firstVariant(place, query()), light);
  assert.equal(firstVariant(place, query("format=spz")), spz);
  assert.equal(firstVariant(place, query("splats=1000000")), full);
  assert.equal(firstVariant(place, query("format=nope")), light);
});

test("the next version is the largest one in the same format that the device can draw", () => {
  assert.equal(finerVariant(place, light, 250_000), good);
  assert.equal(finerVariant(place, good, 250_000), null);
  assert.equal(finerVariant(place, good), full);
  assert.equal(finerVariant(place, full), null);
  assert.equal(finerVariant(place, spz), null);
});

test("the token travels in a header, and a closed link is not asked twice", async () => {
  const asked = answer(() => Response.json({ error: "not_found" }, { status: 404 }));
  await assert.rejects(fromLink("the-token"), ClosedLink);
  assert.equal(asked.mock.callCount(), 1);
  const [url, { headers }] = asked.mock.calls[0]!.arguments as unknown as [string, RequestInit];
  assert.equal(url, "/api/scene");
  assert.deepEqual(headers, { Authorization: "Bearer the-token" });
});

test("a cut is worth another try, and three in a row are not", async () => {
  let tries = 0;
  const cut = async (): Promise<string> => {
    if (++tries < 3) throw new TypeError("no network");
    return "here";
  };
  assert.equal(await patiently(cut, [0, 0]), "here");
  tries = -5;
  await assert.rejects(patiently(cut, [0, 0]), TypeError);
});

test("a download is whole or it is not", async () => {
  const small = { ...light, bytes: 5 };
  const shares: number[] = [];
  answer(() => new Response("12345"));
  assert.equal(new TextDecoder().decode(await download(small, (share) => shares.push(share))), "12345");
  assert.equal(shares.at(-1), 1);

  mock.timers.enable({ apis: ["setTimeout"] });
  for (const [body, words] of [["123", /was cut/], ["1234567", /larger than announced/]] as const) {
    const asked = answer(() => new Response(body), () => new Response(body), () => new Response(body));
    const failed = assert.rejects(download(small), words);
    for (let i = 0; i < 40; i++) {
      await new Promise(setImmediate);
      mock.timers.tick(3000);
    }
    await failed;
    assert.equal(asked.mock.callCount(), 3);
  } // prettier-ignore
});
