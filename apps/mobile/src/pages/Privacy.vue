<script setup lang="ts">
import { text } from "../i18n.ts";
</script>

<template>
  <article>
    <h1>{{ text.privacy.title }}</h1>
    <p>{{ text.privacy.intro }}</p>
    <section v-for="[name, what] in text.privacy.parts" :key="name">
      <h2>{{ name }}</h2>
      <p>{{ what }}</p>
    </section>
  </article>
</template>
