import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";

import { explain, languages, type Facts } from "../src/i18n.ts";

/** Every sentence of a language, with the functions called on typical facts. */
function sentences(from: unknown, facts: unknown = {}): string[] {
  if (typeof from === "string") return [from];
  if (typeof from === "function") return [String((from as (a: unknown, b: unknown) => string)(facts, 1))];
  return Object.values(from as object).flatMap((value) => sentences(value, facts));
}

test("in Spanish it always speaks to «ustedes»", () => {
  const vosotros = /\b(vosotr[oa]s|vuestr[oa]s?|os)\b|(áis|éis)\b|[aei]d(os)?\b(?<=\b(mirad|grabad|entrad|elegid|id|venid|haced|poned|volved|esperad|mandad|comprobad)(os)?)/i;
  const viewer = readFileSync(join(import.meta.dirname, "../../viewer/src/i18n.ts"), "utf8");
  for (const sentence of [...sentences(languages.es), viewer]) expect(sentence).not.toMatch(vosotros);
  expect("Si queréis entrar, mirad aquí").toMatch(vosotros);
});

test("no sentence shows a hole where a fact was missing", () => {
  const facts: Facts[] = [{}, { placed: 25, total: 79, gaps: [[10, 14.5], [61, 70]], seconds: 6, most: 1.5e9 }]; // prettier-ignore
  for (const language of Object.values(languages))
    for (const known of facts)
      for (const sentence of sentences(language.problems, known)) expect(sentence).not.toMatch(/undefined|NaN|null|\[object/);
  expect(explain("lost", facts[1])).toContain("Solo se reconoció el 32 % del recorrido. Donde más se perdió fue de 0:10 a 0:14, de 1:01 a 1:10.");
});

test("only the worst moments of a recording are listed", () => {
  const gaps: [number, number][] = [[11, 12], [31, 35], [46, 54], [67, 69], [103, 107]]; // prettier-ignore
  expect(explain("lost", { gaps })).toMatch(/^Donde más se perdió fue de 0:31 a 0:35, de 0:46 a 0:54, de 1:43 a 1:47\. Graben/);
  expect(explain("lost", { gaps: [[4.1, 4.6]] })).toMatch(/^Donde más se perdió fue en 0:04\. Graben/);
});

test("every problem the API and the worker can report has its own sentence", () => {
  const services = join(import.meta.dirname, "../../../services");
  const read = (folder: string): string =>
    readdirSync(join(services, folder), { recursive: true, encoding: "utf8" })
      .filter((name) => name.endsWith(".py"))
      .map((name) => readFileSync(join(services, folder, name), "utf8"))
      .join("\n");
  const found = [
    ...read("api/dentro_api").matchAll(/Problem\(\s*\d+,\s*"(\w+)"|"code": "(\w+)"|\("(full_\w+)"/g),
    ...read("worker/dentro_worker").matchAll(/^\s*"(\w+)",? *(?:\w+=.*)?\)?$|", "(\w+)"(?:,|\))/gm),
  ].flatMap((match) => match.slice(1).filter(Boolean) as string[]);
  // These never reach a person: either the app deals with them or they are the worker's business.
  const silent = ["not_found", "no_key", "gone", "not_uploading", "not_ready", "incomplete", "missing_file", "internal", "busy"];
  const known = new Set([...Object.keys(languages.es.problems), ...silent]);
  const codes = new Set(found.filter((code) => /^(too_|full_|not_|no_|bad_|hdr|lost|still|gone|upload_|incomplete|invalid|missing_)/.test(code)));
  expect(codes.size).toBeGreaterThan(12);
  expect([...codes].filter((code) => !known.has(code))).toEqual([]);
});
