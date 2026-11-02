<script setup lang="ts">
import AppIcon from './AppIcon.vue'

defineProps<{ to: string }>()
</script>

<template>
  <RouterLink :to="to" class="inline-flex items-center gap-3 rounded-full" aria-label="EduSense">
    <span
      class="flex size-10 items-center justify-center rounded-full bg-primary text-on-primary shadow-cta"
    >
      <AppIcon name="auto_awesome" :size="22" fill />
    </span>
    <span class="text-lg font-semibold text-ink">EduSense</span>
  </RouterLink>
</template>
