/** The cover: opens the link, and brings the place and the code that draws it at the same time. */
import { element } from "./dom.ts";
import { text } from "./i18n.ts";
import { ClosedLink, download, firstVariant, fromFolder, fromLink, listing } from "./place.ts";

const cover = element("cover");
const status = element("status");
const retry = element<HTMLButtonElement>("retry");
const query = new URLSearchParams(location.search);

function choosePlace(places: { name: string; title: string }[]): void {
  status.textContent = places.length ? text.choose : text.empty;
  for (const place of places) {
    const link = document.createElement("a");
    link.href = `?${new URLSearchParams({ ...Object.fromEntries(query), scene: place.name })}`;
    link.textContent = place.title;
    element("places").append(link);
  }
}

function fail(error: unknown, message = text.failed, canRetry = true): void {
  console.error(error);
  cover.classList.remove("gone");
  element("progress").hidden = true;
  element("controls").hidden = true;
  retry.hidden = !canRetry;
  status.textContent = message;
}

async function start(): Promise<void> {
  document.documentElement.lang = text.lang;
  retry.textContent = text.retry;
  retry.addEventListener("click", () => location.reload());
  addEventListener("hashchange", () => location.reload()); // another link pasted over this one
  if (!document.createElement("canvas").getContext("webgl2")) return fail("no WebGL 2", text.unsupported, false);

  const [token, name] = [location.hash.slice(1), query.get("scene")];
  if (!token && !name) {
    // Only the server on the author's computer has a list. On the web, places are private and there is none.
    return listing().then(choosePlace, () => fail("no link", text.noLink, false));
  }
  status.textContent = text.opening;
  const stage = import("./stage.ts");
  stage.catch(() => {}); // reported below, when it is awaited
  const place = await (token ? fromLink(token) : fromFolder(name!));
  element("title").textContent = place.title;
  document.title = `${place.title} · Dentro`;
  for (const credit of place.credits ?? []) {
    const link = document.createElement("a");
    [link.textContent, link.href, link.target, link.rel] = [credit.text, credit.link, "_blank", "noopener noreferrer"];
    element("credits").append(link);
  }

  const variant = firstVariant(place, query);
  const bar = element("progress").firstElementChild as HTMLElement;
  element("progress").hidden = false;
  const bytes = download(variant, (share) => (bar.style.scale = `${share} 1`));
  bytes.catch(() => {});
  const { enter } = await stage;
  const touch = matchMedia("(pointer: coarse)").matches;
  await enter({ place, variant, bytes, query, touch, onEntered: () => cover.classList.add("gone"), onLost: fail });
}

start().catch((error) => {
  if (error instanceof ClosedLink) fail(error, text.closed, false);
  else fail(error);
});
