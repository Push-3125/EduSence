<script setup lang="ts">
import { useRoute } from 'vue-router';

const route = useRoute();
</script>

<template>
  <div class="min-h-screen flex items-center justify-center bg-background p-6">
    <div class="max-w-md w-full rounded-2xl border border-border bg-surface p-6 text-center space-y-2 shadow-[var(--elevation-card)]">
      <p class="text-xs font-semibold uppercase tracking-wider text-primary-text">
        Vue 3 Migration Stub
      </p>
      <h1 class="text-lg font-bold text-text-primary">
        {{ (route.meta.title as string) || route.path }}
      </h1>
      <p class="text-xs text-text-secondary">
        Route <code class="font-mono">{{ route.fullPath }}</code> đang chờ migrate ở Bước 3.
      </p>
    </div>
  </div>
</template>
