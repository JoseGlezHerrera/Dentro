<script setup lang="ts">
import { text } from "../i18n.ts";
</script>

<template>
  <article>
    <h1>{{ text.privacy.title }}</h1>
    <p>{{ text.privacy.intro }}</p>
    <section v-for="[name, what, links] in text.privacy.parts" :key="name">
      <h2>{{ name }}</h2>
      <p>{{ what }}</p>
      <p v-for="[label, address] in links" :key="address"><a :href="address" target="_blank" rel="noopener">{{ label }}</a></p>
    </section>
  </article>
</template>
