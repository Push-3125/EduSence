<script setup lang="ts">
defineProps<{ to: string }>()
</script>

<template>
  <RouterLink :to="to" class="inline-flex items-center gap-2.5 rounded-lg group" aria-label="EduSense">
    <span
      class="flex size-9 items-center justify-center rounded-xl border border-primary-strong bg-primary text-on-primary shadow-xs transition-transform duration-150 group-hover:scale-105"
    >
      <svg class="size-5" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path
          d="M12 2L14.39 8.26L21 9.27L16 13.97L17.18 20.73L12 17.5L6.82 20.73L8 13.97L3 9.27L9.61 8.26L12 2Z"
          fill="currentColor"
        />
      </svg>
    </span>
    <span class="flex flex-col leading-none">
      <span class="text-lg font-extrabold tracking-tight text-ink font-sans">EduSense</span>
      <span class="mt-0.5 text-[10px] font-bold tracking-wider text-primary uppercase">Study Buddy</span>
    </span>
  </RouterLink>
</template>
