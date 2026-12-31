<script setup lang="ts">
import { ref } from "vue";

import { text } from "../i18n.ts";

const { what, label } = defineProps<{ what: string; label: string }>();
const copied = ref(false);
const byHand = ref(false);

async function copy(): Promise<void> {
  try {
    await navigator.clipboard.writeText(what);
    copied.value = true;
    setTimeout(() => (copied.value = false), 2500);
  } catch {
    byHand.value = true; // some browsers do not let a page copy: show it instead
  }
}
</script>

<template>
  <input v-if="byHand" class="byhand" readonly :value="what" :aria-label="label" @focus="($event.target as HTMLInputElement).select()" />
  <button v-else type="button" @click="copy"><span aria-live="polite">{{ copied ? text.place.copied : label }}</span></button>
</template>
