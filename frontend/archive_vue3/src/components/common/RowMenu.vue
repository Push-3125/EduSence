<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

import AppIcon from './AppIcon.vue'

withDefaults(defineProps<{ label: string; icon?: string; text?: string }>(), {
  icon: 'more_vert',
  text: '',
})

const open = ref(false)
const root = ref<HTMLElement | null>(null)

function closeOutside(event: MouseEvent): void {
  if (!root.value?.contains(event.target as Node)) open.value = false
}

onMounted(() => document.addEventListener('click', closeOutside))
onBeforeUnmount(() => document.removeEventListener('click', closeOutside))
</script>

<template>
  <div ref="root" class="relative" @keydown.esc="open = false">
    <button
      v-if="text"
      type="button"
      class="btn btn-primary min-h-11"
      aria-haspopup="true"
      :aria-expanded="open"
      @click="open = !open"
    >
      <AppIcon :name="icon" :size="20" />
      {{ text }}
      <AppIcon name="expand_more" :size="18" />
    </button>
    <button
      v-else
      type="button"
      class="btn-icon"
      :aria-label="label"
      aria-haspopup="true"
      :aria-expanded="open"
      @click="open = !open"
    >
      <AppIcon :name="icon" />
    </button>
    <div
      v-if="open"
      class="absolute top-full right-0 z-20 mt-1.5 w-56 overscroll-contain rounded-2xl border-2 border-line bg-card p-2 text-left text-sm font-bold shadow-card [&>*]:flex [&>*]:w-full [&>*]:cursor-pointer [&>*]:items-center [&>*]:gap-2.5 [&>*]:rounded-xl [&>*]:px-3 [&>*]:py-2 [&>*:hover]:bg-muted"
      @click="open = false"
    >
      <slot />
    </div>
  </div>
</template>
