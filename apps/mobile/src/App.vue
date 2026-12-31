<script setup lang="ts">
import { RouterLink, RouterView } from "vue-router";

import { speak, text } from "./i18n.ts";
</script>

<template>
  <header class="top">
    <RouterLink to="/" class="brand"><img src="/door.svg" alt="" width="36" height="36" />Dentro</RouterLink>
    <button type="button" class="quiet" :lang="text.other.lang" @click="speak(text.other.lang)">{{ text.other.name }}</button>
  </header>
  <main>
    <!-- A different place is a different page, even when only the key after the # changes. -->
    <RouterView v-slot="{ Component, route }"><component :is="Component" :key="route.path + route.hash" /></RouterView>
  </main>
  <footer>
    <RouterLink to="/privacidad">{{ text.home.privacy }}</RouterLink>
  </footer>
</template>
