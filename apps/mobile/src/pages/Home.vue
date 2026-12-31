<script setup lang="ts">
import { RouterLink } from "vue-router";

import { text } from "../i18n.ts";
import Door from "../parts/Door.vue";
import { known } from "../places.ts";
</script>

<template>
  <section class="hero">
    <Door />
    <h1>{{ text.home.title }}</h1>
    <p>{{ text.home.lead }}</p>
    <RouterLink to="/nuevo" class="main">{{ text.home.start }}</RouterLink>
  </section>

  <section v-if="known.length">
    <h2>{{ text.home.mine }}</h2>
    <ul class="places">
      <li v-for="place in known" :key="place.key">
        <RouterLink :to="{ path: '/sitio', hash: `#${place.key}` }">{{ place.title }}</RouterLink>
      </li>
    </ul>
  </section>

  <section>
    <h2>{{ text.home.how }}</h2>
    <ol class="steps">
      <li v-for="[name, what] in text.home.steps" :key="name">
        <strong>{{ name }}</strong><span>{{ what }}</span>
      </li>
    </ol>
    <p class="aside">{{ text.home.beta }}</p>
  </section>
</template>
