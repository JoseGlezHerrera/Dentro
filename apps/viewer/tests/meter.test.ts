import assert from "node:assert/strict";
import { test } from "node:test";

import { summarize } from "../src/meter.ts";

test("steady 60 Hz", () => {
  const rate = summarize(Array.from({ length: 600 }, () => 1000 / 60));
  assert.deepEqual([rate.fps, rate.fpsSlowest, rate.stutters, rate.seconds], [60, 60, 0, 10]);
});

test("a few long frames barely move the average but show in the slowest", () => {
  const gaps = Array.from({ length: 300 }, (_, i) => (i % 60 === 0 ? 120 : 1000 / 60));
  const rate = summarize(gaps);
  assert.ok(rate.fps > 50);
  assert.ok(rate.fpsSlowest < 20);
  assert.equal(rate.stutters, 5);
});

test("nothing measured", () => assert.equal(summarize([]).fps, 0));
