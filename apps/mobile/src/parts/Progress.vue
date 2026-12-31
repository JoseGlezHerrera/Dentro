<script setup lang="ts">
defineProps<{ share: number; label: string }>();
</script>

<template>
  <div class="progress" role="progressbar" :aria-label="label" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="Math.round(share * 100)">
    <span :style="{ scale: `${share} 1` }"></span>
  </div>
</template>
