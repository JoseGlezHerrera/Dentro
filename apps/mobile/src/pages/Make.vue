<script setup lang="ts">
import { ref, shallowRef } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import { ApiError, ask, type Plan, type Problem } from "../api.ts";
import { explain, text } from "../i18n.ts";
import { keep, recall } from "../memory.ts";
import Tips from "../parts/Tips.vue";
import { remember } from "../places.ts";
import { startUpload } from "../upload.ts";
import { judge, look } from "../video.ts";

const router = useRouter();
// An invitation can be a link with the code in it: nobody has to type it.
const code = ref(useRoute().hash.slice(1) || recall("code") || "");
const title = ref("");
const agreed = ref(false);
const video = shallowRef<File | null>(null);
const wrong = shallowRef<Problem | null>(null);
const refused = ref("");
const busy = ref(false);

async function pick(event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0];
  if (!file) return;
  video.value = file;
  wrong.value = judge(file, null);
  if (wrong.value) return;
  const shape = await look(file);
  if (video.value === file) wrong.value = judge(file, shape);
}

async function send(): Promise<void> {
  const file = video.value;
  if (!file || wrong.value || busy.value) return;
  busy.value = true;
  refused.value = "";
  try {
    const wanted = { code: code.value, title: title.value, bytes: file.size, agreed: agreed.value };
    const { key, upload } = await ask<{ key: string; upload: Plan }>("POST", "/places", undefined, wanted);
    keep("code", code.value);
    remember(key, title.value.trim());
    startUpload(file, key, upload);
    await router.replace({ path: "/sitio", hash: `#${key}` });
  } catch (error) {
    refused.value = error instanceof ApiError ? explain(error.code, error.facts) : text.strange;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <form @submit.prevent="send">
    <h1>{{ text.make.title }}</h1>

    <label class="field">
      <span>{{ text.make.name }}</span>
      <input v-model="title" name="title" required maxlength="80" autocomplete="off" :placeholder="text.make.nameHint" />
    </label>

    <div class="field">
      <span>{{ text.make.video }}</span>
      <Tips />
      <label class="picker" :class="{ chosen: video }">
        <input type="file" name="video" accept="video/*" required :aria-describedby="wrong ? 'wrong' : undefined" @change="pick" />
        <template v-if="video"><strong>{{ video.name }}</strong><span>{{ text.make.change }}</span></template>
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
    <button class="main" :disabled="busy || Boolean(wrong)">{{ busy ? text.make.starting : text.make.send }}</button>
  </form>
</template>
