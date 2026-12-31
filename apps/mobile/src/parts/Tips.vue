<script setup lang="ts">
import { text } from "../i18n.ts";

defineProps<{ open?: boolean }>();
</script>

<template>
  <details class="tips" :open="open">
    <summary>{{ text.make.tips }}</summary>
    <ul>
      <li v-for="tip in text.make.tipList" :key="tip">{{ tip }}</li>
    </ul>
  </details>
</template>
