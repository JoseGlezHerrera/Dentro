/**
 * The journey with the Android app, on a pretend phone: a guided recording of a virtual room, an upload that nothing
 * stops, the news that the place is ready, and a recording that is no good. `app.sh` prepares everything it needs.
 *   node e2e/app.ts SERIAL ADDRESS FOLDER STORAGE_PORT LINE_PORT
 */
import assert from "node:assert/strict";
import { setTimeout as sleep } from "node:timers/promises";

import { Android, Line, type Leg } from "./android.ts";

const [serial, address, folder, storage, line] = process.argv.slice(2) as [string, string, string, string, string];
const APP = "io.github.joseglezherrera.dentro";
const phone = new Android(serial, APP, folder);
const wire = new Line(Number(line), Number(storage), 5_000_000);
const say = (words: string): void => console.log(`${process.uptime().toFixed(0).padStart(4)} s  ${words}`);
/** What the guide has said, in order: `7 s SLOWER`. */
const hints = (): string[] => [...phone.shell("logcat -d -s DentroCapture:D").matchAll(/At (\d+ s): (\w+)/g)].map(([, at, hint]) => `${at} ${hint}`);

async function until(what: string, seconds: number, happens: () => boolean): Promise<void> {
  for (const end = Date.now() + seconds * 1000; Date.now() < end; await sleep(700)) if (happens()) return;
  throw new Error(`waited ${seconds} s until ${what}`);
}

/** From the page that offers to record until the recording has started. It has to stand where the walk begins. */
async function openCamera(from: Leg): Promise<void> {
  await phone.walk({ ...from, seconds: 0.3, turning: 0 });
  await page.touch("Grabar el sitio");
  page.close();
  await until("the camera opens", 10, () => phone.screen().some(({ words }) => words.startsWith("Ponte en una esquina")));
  await phone.touch("Empezar a grabar");
}
/** From the end of the recording until the video is on its way. */
async function send(taken: string, title: string): Promise<void> {
  page = await phone.page();
  await page.until(taken);
  await page.write("title", title);
  await page.write("code", address.split("#")[1]!);
  await page.touch("Lo entiendo");
  await page.touch("Subir el vídeo");
  await page.until("Subiendo el vídeo");
}
const waiting = (): string | undefined => phone.jobs().find(({ service }) => service === "WaitService")?.id;
/** The app asks how it is going every few minutes, and here every moment. */
const news = (seconds: number, title: string): Promise<void> => until(`there is news of ${title}`, seconds, () => {
  if (waiting()) phone.shell(`cmd jobscheduler run -f ${APP} ${waiting()}`);
  return phone.notices().some((notice) => notice.includes(`«${title}»`));
}); // prettier-ignore
const videos = (): string => phone.shell(`run-as ${APP} find files -name '*.mp4*'`);

phone.shell(`pm clear ${APP}`);
phone.shell(`pm grant ${APP} android.permission.CAMERA && pm grant ${APP} android.permission.POST_NOTIFICATIONS`);
phone.shell(`cmd locale set-app-locales ${APP} --locales es-ES`);
phone.shell("logcat -c");
phone.open();
let page = await phone.page();
await page.touch("Guardar un sitio");
await page.until("Antes de subirlo");
phone.photo("1-form");
await openCamera({ seconds: 0, turning: 0, pitch: -2 });

// Three laps, and a moment of hurry in the first one.
const walk = phone.walk(
  { seconds: 6, turning: 24, pitch: -2 }, { seconds: 2, turning: 75, pitch: -2 }, { seconds: 16, turning: 24, pitch: -2 },
  { seconds: 17, turning: 24, pitch: -28 }, { seconds: 19, turning: 24, pitch: 24 },
); // prettier-ignore
await sleep(7600);
phone.photo("2-hurry");
await walk;
phone.photo("3-done");
const steps = hints().map((hint) => hint.split(" ")[2]!).filter((hint) => ["SLOWER", "DOWN", "UP", "DONE"].includes(hint));
assert.deepEqual([...new Set(steps)], ["SLOWER", "DOWN", "UP", "DONE"], `it said: ${hints().join(", ")}`);
say(`it guided three laps, and said: ${hints().join(", ")}`);
await phone.touch("Terminar");
await send("Vídeo de 1:", "El piso virtual");
phone.photo("4-sending");
page.close();
say("the recording is on its way");

// They leave the app. Then the line goes, and Android stops the app.
const sent = (): number => Number(/android\.progress=Integer \((\d+)\)/.exec(phone.shell("dumpsys notification --noredact"))?.[1] ?? 0);
phone.key("HOME");
await until("a good part has arrived", 60, () => sent() > 350);
wire.cut();
await sleep(1500);
const before = sent();
phone.shell(`run-as ${APP} kill -9 $(pidof ${APP})`);
await sleep(1500);
assert(phone.jobs().some(({ service }) => service === "SendService"), "Android has to know that there is something left to send");
wire.mend();
await until("everything has arrived", 90, () => Boolean(waiting()));
say(`the line was cut at ${Math.round(before / 10)} % and the app was killed, and the upload ended by itself`);

assert.match(videos(), /sending/, "the recording waits on the phone until the place is ready");
await news(400, "El piso virtual");
assert.deepEqual(phone.notices(), ["Ya puedes entrar en «El piso virtual»"]);
assert.equal(videos(), "", "and not a moment longer");
phone.shell("cmd statusbar expand-notifications");
await sleep(1000);
phone.photo("5-news");
await phone.touch("Ya puedes entrar en «El piso virtual»");
page = await phone.page();
await page.until("Compartir");
const key = await page.read<string>("location.hash.slice(1)");
await sleep(1000); // Android fades it in
phone.photo("6-place");
say(`the phone tells that it is ready, and opens it: ${/Solo se reconoció el \d+ %/.exec(await page.words())?.[0] ?? "it was recognised whole"}`);

await page.touch("De acuerdo, crear el enlace");
await page.touch("Mandar");
await until("the phone's own menu opens", 10, () => /topResumedActivity=.*ChooserActivity/.test(phone.shell("dumpsys activity activities")));
phone.photo("7-share");
phone.key("BACK");
await sleep(800);
await page.touch("Borrar este sitio");
await page.touch("Borrar para siempre");
await page.until("Ya no queda nada de este sitio");
assert.deepEqual([phone.notices(), phone.jobs()], [[], []]);
assert(key.length === 43 && !phone.shell("logcat -d").includes(key), "the key does not go to the phone's log");
say("it shares with the phone's own menu, deletes, and leaves no key in the log");

// Somebody turns where they are. It looks right on the screen, and nothing can be made of it.
const spot: Leg = { seconds: 13, turning: 24, pitch: -2, reach: 0 };
await page.touch("Ir al inicio");
await page.touch("Guardar un sitio");
await openCamera(spot);
await phone.walk(spot);
await phone.touch("Terminar");
await phone.touch("Terminar así");
await send("Vídeo de 0:", "El sitio quieto");
page.close();
phone.key("HOME");
await until("the short video has arrived", 60, () => Boolean(waiting()));
await news(120, "El sitio quieto");
assert.deepEqual(phone.notices(), ["«El sitio quieto» no ha salido bien"]);
assert.match(videos(), /recordings/, "the recording goes back, because there may be no other");
phone.open(); // by its icon, and not from the notification
page = await phone.page();
await page.until("No ha salido bien");
await sleep(1000);
phone.photo("8-refused");
const why = /No ha salido bien\s+([^\n]+)/.exec(await page.words())![1]!;
assert.match(why, /desde un mismo punto/, "it has to say what they did wrong, and not only that it went wrong");
assert.deepEqual(phone.notices(), [], "whoever is looking at it does not need the notification");
say(`a recording made on the spot is refused and given back: ${why}`);

await page.touch("Borrar este sitio");
await page.touch("Borrar para siempre");
await page.until("Ver el vídeo");
// As if the phone had gone off while it was writing down what the recording is like.
phone.shell(`run-as ${APP} sh -c 'for note in files/recordings/*.json; do : > $note; done'`);
await page.touch("Ver el vídeo");
await page.until("Vídeo de 0:");
await sleep(500);
phone.photo("9-given-back");
assert(await page.read<boolean>("document.querySelector('.taken img')?.naturalWidth > 0"), "it has a picture that tells which one it is");
await page.touch("Borrar este vídeo");
await page.touch("Borrarlo");
await page.until("Grabar el sitio");
assert.equal(phone.shell(`run-as ${APP} find files/recordings files/sending -type f`), "", "nothing of it is left on the phone");
say("deleting the place offers its recording once more, and deleting that leaves nothing");
process.exit(0);
