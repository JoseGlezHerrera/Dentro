import { expect, test } from "vitest";

import { judge } from "../src/video.ts";

const file = { name: "20261231_133409.mp4", size: 200e6, type: "video/mp4" };
const good = { seconds: 100, width: 2160, height: 3840 };

test("lets a normal video through, and one this browser cannot open", () => {
  expect(judge(file, good)).toBeNull();
  expect(judge(file, null)).toBeNull();
  expect(judge({ ...file, type: "" }, null)).toBeNull(); // some file managers do not tell the type
});

test("says before the upload what the worker would say after it", () => {
  expect(judge({ ...file, name: "notes.pdf", type: "application/pdf" }, null)?.code).toBe("not_a_video");
  expect(judge({ ...file, size: 3e9 }, good)?.code).toBe("too_heavy");
  expect(judge(file, { ...good, seconds: 6.4 })).toEqual({ code: "too_short", seconds: 6 });
  expect(judge(file, { ...good, seconds: 301 })?.code).toBe("too_long");
  expect(judge(file, { ...good, width: 360, height: 640 })?.code).toBe("too_small");
});
