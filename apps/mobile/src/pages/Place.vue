<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from "vue";
import { RouterLink, useRoute } from "vue-router";

import { ApiError, ask, type Link, type PlaceState, type Plan, type Step } from "../api.ts";
import { day, explain, text } from "../i18n.ts";
import Copy from "../parts/Copy.vue";
import Progress from "../parts/Progress.vue";
import Tips from "../parts/Tips.vue";
import { phone } from "../phone.ts";
import { doorOf, forget, homeOf, isKey, known, remember } from "../places.ts";
import { startUpload, uploadOf, type Sending } from "../upload.ts";

const ASK_EVERY = 5000;
/** How much of the wait each step takes, so the bar moves at an even pace and never goes back. */
const PACE: [Step, number][] = [["frames", 0.03], ["cameras", 0.17], ["train", 0.75], ["publish", 0.05]]; // prettier-ignore

const key = useRoute().hash.slice(1);
const place = ref<PlaceState | null>(null);
const over = ref<"" | "lost" | "removed">(isKey(key) ? "" : "lost");
const trouble = ref("");
const upload = shallowRef<Sending>();
const days = ref("");
const closing = ref("");
const removing = ref(false);
/** The app still has a recording. It may be the one of this place, if it was not ready. */
const left = ref(false);
const busy = ref(false);
/** Only if they let it: nobody should wait for a notice that will not come. */
const tells = ref(false);
const news = computed(() => (tells.value ? text.app.tells : text.app.silent));
const canSend = Boolean(phone) || "share" in navigator;
const title = computed(() => place.value?.title ?? known.find((one) => one.key === key)?.title);

const share = computed(() => {
  const { step, share: part } = place.value ?? {};
  const at = PACE.findIndex(([name]) => name === step);
  if (at < 0) return 0;
  return PACE.slice(0, at).reduce((sum, [, size]) => sum + size, 0) + PACE[at]![1] * (part ?? 0);
});

async function look(): Promise<void> {
  if (phone && document.visibilityState !== "hidden") tells.value = await phone.tells(); // they may be back from the settings
}

let timer: ReturnType<typeof setTimeout> | undefined;
async function refresh(): Promise<void> {
  clearTimeout(timer);
  // A page nobody is looking at asks nothing.
  if (over.value || upload.value || document.visibilityState === "hidden") return;
  try {
    place.value = await ask<PlaceState>("GET", "/place", key);
    trouble.value = "";
    remember(key, place.value.title);
  } catch (error) {
    if (error instanceof ApiError && error.code === "not_found") over.value = "lost";
    else tell(error);
  }
  clearTimeout(timer);
  const moving = !place.value || place.value.status === "queued" || place.value.status === "working";
  if (!moving) void phone?.forget(key, place.value!.status !== "ready"); // they are seeing how it ended
  if (moving && !over.value) timer = setTimeout(refresh, ASK_EVERY);
}

/** Another window got there first: what this one shows is old. */
const OUTDATED = ["not_uploading", "not_ready"];

function tell(error: unknown): void {
  if (error instanceof ApiError && OUTDATED.includes(error.code)) return void refresh();
  trouble.value = error instanceof ApiError ? explain(error.code, error.facts) : text.strange;
}

async function act(what: () => Promise<void>): Promise<void> {
  if (busy.value) return;
  [busy.value, trouble.value] = [true, ""];
  try {
    await what();
  } catch (error) {
    tell(error);
  } finally {
    busy.value = false;
  }
}

function follow(going: Sending): void {
  upload.value = going;
  going.done.then((state) => (place.value = state), tell).finally(() => {
    upload.value = undefined;
    if (!trouble.value) void refresh();
  });
}

function goOn(event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0];
  return act(async () => {
    if (!file) return;
    const plan = await ask<Plan>("POST", "/place/upload", key);
    if (file.size === plan.bytes) follow(startUpload(file, key, plan));
    else trouble.value = text.place.otherVideo;
  });
}

const enter = (): Promise<void> =>
  act(async () => {
    const { token } = await ask<Link>("POST", "/place/preview", key);
    location.assign(doorOf(token));
  });

const create = (): Promise<void> =>
  act(async () => {
    const link = await ask<Link>("POST", "/place/links", key, { days: days.value ? Number(days.value) : null, agreed: true });
    place.value?.links.unshift(link);
  });

/** Closing the phone's own menu without choosing anybody is not a failure. */
async function send(link: Link): Promise<void> {
  const [words, url] = [text.place.sendText(place.value!.title), doorOf(link.token)];
  await (phone ? phone.share(`${words} ${url}`) : navigator.share({ text: words, url })).catch(() => {});
}

const close = (link: Link): Promise<void> =>
  act(async () => {
    await ask("DELETE", `/place/links/${link.id}`, key);
    place.value!.links = place.value!.links.filter((l) => l.id !== link.id);
  });

const remove = (): Promise<void> =>
  act(async () => {
    await ask("DELETE", "/place", key);
    const unfinished = place.value?.status !== "ready";
    uploadOf(key)?.stop();
    if (phone) {
      await phone.forget(key, unfinished);
      left.value = unfinished && Boolean(await phone.kept());
    }
    forget(key);
    over.value = "removed";
  });

onMounted(() => {
  document.addEventListener("visibilitychange", refresh);
  document.addEventListener("visibilitychange", look);
  void look();
  const going = uploadOf(key);
  if (going) follow(going);
  else void refresh();
});
onBeforeUnmount(() => {
  document.removeEventListener("visibilitychange", refresh);
  document.removeEventListener("visibilitychange", look);
  clearTimeout(timer);
  over.value ||= "lost"; // an answer still on its way must not start the clock again
});
</script>

<template>
  <section v-if="over" class="end">
    <p role="status">{{ left ? text.app.left : text.place[over] }}</p>
    <RouterLink v-if="left" to="/nuevo">{{ text.app.see }}</RouterLink>
    <RouterLink to="/" class="main">{{ text.place.home }}</RouterLink>
    <RouterLink v-if="over === 'lost' && isKey(key)" to="/" @click="forget(key)">{{ text.place.unlist }}</RouterLink>
  </section>

  <template v-else>
    <h1 v-if="title">{{ title }}</h1>

    <section class="state" aria-live="polite">
      <template v-if="upload">
        <h2>{{ text.place.sending }}</h2>
        <Progress :share="upload.progress.sent / upload.progress.total" :label="text.place.sending" />
        <p v-if="upload.progress.wifi">{{ text.app.waiting }}</p>
        <p v-else>{{ upload.progress.stuck ? text.place.waitingNetwork : text.place.sent(upload.progress.sent, upload.progress.total) }}</p>
        <p class="aside">{{ phone ? `${text.app.leave} ${news}` : text.place.stay }}</p>
        <button v-if="upload.progress.wifi" type="button" @click="upload.hurry?.()">{{ text.app.now }}</button>
      </template>

      <template v-else-if="!place">
        <p v-if="!trouble">{{ text.loading }}</p>
      </template>

      <template v-else-if="place.status === 'uploading'">
        <h2>{{ text.place.cut }}</h2>
        <p>{{ phone ? text.app.elsewhere : text.place.cutHow }}</p>
        <label v-if="!phone" class="picker">
          <input type="file" name="video" accept="video/*" :disabled="busy" @change="goOn" />
          <strong>{{ text.make.pick }}</strong>
        </label>
      </template>

      <template v-else-if="place.status === 'queued'">
        <h2>{{ text.place.queued }}</h2>
        <p>{{ place.asleep ? text.place.asleep : text.place.ahead(place.ahead ?? 0) }}</p>
        <p class="aside">{{ phone ? `${text.app.patience} ${news}` : text.place.patience }}</p>
      </template>

      <template v-else-if="place.status === 'working'">
        <h2>{{ text.place.working }}</h2>
        <Progress :share="share" :label="text.place.working" />
        <p>{{ text.place.steps[place.step ?? "frames"] }}</p>
        <p class="aside">{{ phone ? `${text.app.patience} ${news}` : text.place.patience }}</p>
      </template>

      <template v-else-if="place.status === 'failed'">
        <h2>{{ text.place.failed }}</h2>
        <p>{{ place.problem ? explain(place.problem.code, place.problem) : text.strange }}</p>
        <RouterLink to="/nuevo" class="main">{{ text.place.again }}</RouterLink>
        <Tips open />
      </template>

      <template v-else>
        <button type="button" class="main" :disabled="busy" @click="enter">{{ text.place.enter }}</button>
        <p v-if="place.problem" class="aside">{{ text.weak }} {{ explain(place.problem.code, place.problem) }}</p>
      </template>
    </section>

    <p v-if="trouble" class="trouble" role="alert">
      {{ trouble }}
      <button v-if="!place" type="button" @click="refresh">{{ text.retry }}</button>
    </p>

    <section v-if="place?.status === 'ready'" class="share">
      <h2>{{ text.place.share }}</h2>
      <p>{{ text.place.shareNotice }}</p>
      <label class="lasts">
        {{ text.place.lasts }}
        <select v-model="days" name="days">
          <option v-for="(name, value) in text.place.lasting" :key="value" :value="value">{{ name }}</option>
        </select>
      </label>
      <button type="button" :disabled="busy" @click="create">{{ text.place.create }}</button>

      <template v-if="place.links.length">
        <h3>{{ text.place.links }}</h3>
        <ul class="links">
          <li v-for="link in place.links" :key="link.id">
            <span>{{ link.expires_at ? text.place.until(day(link.expires_at)) : text.place.forever }}</span>
            <template v-if="closing === link.id">
              <p>{{ text.place.closeSure }}</p>
              <button type="button" class="danger" :disabled="busy" @click="close(link)">{{ text.place.close }}</button>
              <button type="button" @click="closing = ''">{{ text.back }}</button>
            </template>
            <template v-else>
              <button v-if="canSend" type="button" class="warm" @click="send(link)">{{ text.place.send }}</button>
              <Copy :what="doorOf(link.token)" :label="text.place.copy" />
              <button type="button" class="quiet" @click="closing = link.id">{{ text.place.close }}</button>
            </template>
          </li>
        </ul>
      </template>
    </section>

    <section class="key">
      <p>{{ phone ? text.app.keep : text.place.keep }}</p>
      <Copy :what="homeOf(key)" :label="text.place.copyKey" />
    </section>

    <section v-if="place || upload" class="remove">
      <template v-if="removing">
        <p>{{ text.place.removeSure }}</p>
        <button type="button" class="danger" :disabled="busy" @click="remove">{{ text.place.removeYes }}</button>
        <button type="button" @click="removing = false">{{ text.place.removeNo }}</button>
      </template>
      <button v-else type="button" class="quiet" @click="removing = true">{{ text.place.remove }}</button>
    </section>
  </template>
</template>
