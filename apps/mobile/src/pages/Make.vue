<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { ask, type Plan, type Problem } from "../api.ts";
import { explain, text, type Facts } from "../i18n.ts";
import { keep, recall } from "../memory.ts";
import Tips from "../parts/Tips.vue";
import { phone, type Recording } from "../phone.ts";
import { remember } from "../places.ts";
import { startUpload } from "../upload.ts";
import { judge, look } from "../video.ts";

const router = useRouter();
// An invitation can be a link with the code in it: nobody has to type it.
const code = ref(useRoute().hash.slice(1) || recall("code") || "");
const title = ref("");
const agreed = ref(false);
/** From this browser, or from the app's camera. */
const file = shallowRef<File | null>(null);
const recording = shallowRef<Recording | null>(null);
const unsent = ref(false);
const saved = ref(false);
const discarding = ref(false);
const wrong = shallowRef<Problem | null>(null);
const refused = ref("");
type Doing = "copying" | "starting" | "opening" | "saving" | "discarding";
const busy = ref<Doing | "">("");
/** Sending would use their mobile data: they decide. */
const costly = ref(false);
const bytes = computed(() => recording.value?.bytes ?? file.value?.size ?? 0);

async function pick(event: Event): Promise<void> {
  const chosen = (event.target as HTMLInputElement).files?.[0];
  if (!chosen) return;
  file.value = chosen;
  wrong.value = judge(chosen, null);
  if (wrong.value) return;
  const shape = await look(chosen);
  if (file.value === chosen) wrong.value = judge(chosen, shape);
}

function take(taken: Recording | null, before = false): void {
  if (!taken) return; // they came back without another one: the one they had is still good
  [recording.value, unsent.value, saved.value, discarding.value] = [taken, before, false, false];
  wrong.value = judge({ name: taken.path, size: taken.bytes, type: "video/mp4" }, taken);
}

async function act(doing: Doing, what: () => Promise<void>): Promise<void> {
  if (busy.value) return;
  [busy.value, refused.value, costly.value] = [doing, "", false];
  try {
    await what();
  } catch (error) {
    const { code = "strange", facts } = error as { code?: string; facts?: Facts };
    refused.value = explain(code, facts);
  } finally {
    busy.value = "";
  }
}

/** A copy of one of their own videos can always go. A recording only if they have just made it, and say that they will do it again. */
const copy = computed(() => (recording.value?.picked ? recording.value : null));
const spare = computed(() => (unsent.value ? copy.value : recording.value));
const record = (): Promise<void> => act("opening", async () => take(await phone!.record(spare.value)));
const save = (): Promise<void> => act("saving", () => phone!.save(recording.value!).then(() => void (saved.value = true)));
const choose = (): Promise<void> => act("copying", async () => take(await phone!.pick(copy.value)));
const discard = (): Promise<void> =>
  act("discarding", async () => {
    await phone!.discard(recording.value!);
    [recording.value, wrong.value] = [null, null];
    take(await phone!.kept(), true); // there may be another one waiting
  });

async function send(wifi?: boolean): Promise<void> {
  if (!bytes.value || wrong.value) return;
  await act("starting", async () => {
    if (phone && wifi === undefined && (await phone.metered())) {
      costly.value = true;
      return;
    }
    const wanted = { code: code.value, title: title.value, bytes: bytes.value, agreed: agreed.value };
    const { key, upload } = await ask<{ key: string; upload: Plan }>("POST", "/places", undefined, wanted);
    keep("code", code.value);
    remember(key, title.value.trim());
    if (phone) await phone.send(recording.value!, key, title.value.trim(), wifi ?? false);
    else startUpload(file.value!, key, upload);
    await router.replace({ path: "/sitio", hash: `#${key}` });
  });
}

onMounted(async () => {
  if (phone) take(await phone.kept(), true);
});
</script>

<template>
  <form @submit.prevent="send()">
    <h1>{{ text.make.title }}</h1>

    <label class="field">
      <span>{{ text.make.name }}</span>
      <input v-model="title" name="title" required maxlength="80" autocomplete="off" :placeholder="text.make.nameHint" />
    </label>

    <div class="field">
      <span>{{ text.make.video }}</span>
      <Tips />
      <template v-if="phone">
        <div v-if="recording" class="taken">
          <img v-if="recording.poster" :src="recording.poster" alt="" />
          <strong>{{ text.app.taken(recording.seconds, recording.bytes) }}</strong>
          <span v-if="unsent">{{ text.app.unsent }}</span>
          <span v-if="recording.doubt">{{ text.app.doubts[recording.doubt] }}</span>
          <template v-if="discarding">
            <span>{{ text.app.discardSure }}</span>
            <button type="button" class="danger" :disabled="Boolean(busy)" @click="discard">{{ text.app.discardYes }}</button>
            <button type="button" @click="discarding = false">{{ text.back }}</button>
          </template>
          <template v-else>
            <template v-if="!recording.picked">
              <span>{{ text.app.goes }}</span>
              <button type="button" class="quiet" :disabled="Boolean(busy) || saved" @click="save">{{ saved ? text.app.saved : text.app.save }}</button>
            </template>
            <button type="button" class="quiet" :disabled="Boolean(busy)" @click="discarding = true">{{ text.app.discard }}</button>
          </template>
        </div>
        <button type="button" :class="recording ? '' : 'main'" :disabled="Boolean(busy)" @click="record">{{ !recording ? text.app.record : spare ? text.app.again : text.app.another }}</button>
        <small>{{ text.app.google }} <RouterLink to="/privacidad">{{ text.app.googleMore }}</RouterLink></small>
        <button type="button" class="quiet" :disabled="Boolean(busy)" @click="choose">{{ busy === "copying" ? text.app.copying : text.app.pick }}</button>
      </template>
      <label v-else class="picker" :class="{ chosen: file }">
        <input type="file" name="video" accept="video/*" required :aria-describedby="wrong ? 'wrong' : undefined" @change="pick" />
        <template v-if="file"><strong>{{ file.name }}</strong><span>{{ text.make.change }}</span></template>
        <strong v-else>{{ text.make.pick }}</strong>
      </label>
      <p v-if="wrong" id="wrong" class="trouble" role="alert">{{ explain(wrong.code, wrong) }}</p>
    </div>

    <label class="field">
      <span>{{ text.make.code }}</span>
      <input v-model="code" name="code" required maxlength="40" autocomplete="off" autocapitalize="characters" spellcheck="false" />
    </label>

    <section class="before">
      <h2>{{ text.make.before }}</h2>
      <ul>
        <li v-for="notice in text.make.notices" :key="notice">{{ notice }}</li>
      </ul>
      <p><RouterLink to="/privacidad">{{ text.privacy.title }}</RouterLink></p>
      <label class="agree"><input v-model="agreed" type="checkbox" name="agreed" required />{{ text.make.agree }}</label>
    </section>

    <p v-if="refused" class="trouble" role="alert">{{ refused }}</p>
    <section v-if="costly" class="before" role="alert">
      <p>{{ text.app.mobileData(bytes) }}</p>
      <button type="button" class="main" @click="send(false)">{{ text.app.now }}</button>
      <button type="button" @click="send(true)">{{ text.app.later }}</button>
    </section>
    <button v-else :class="phone && !recording ? '' : 'main'" :disabled="Boolean(busy || wrong) || (Boolean(phone) && !recording)">
      {{ busy === "starting" ? text.make.starting : text.make.send }}
    </button>
  </form>
</template>
