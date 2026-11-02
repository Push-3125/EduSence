<script setup lang="ts">
import { ref, watch } from 'vue'

import AppIcon from './AppIcon.vue'

const props = defineProps<{ open: boolean; title: string }>()
const emit = defineEmits<{ close: [] }>()

const dialog = ref<HTMLDialogElement | null>(null)

watch(
  [() => props.open, dialog],
  ([open, element]) => {
    if (!element) return
    if (open && !element.open) element.showModal?.()
    if (!open && element.open) element.close?.()
  },
  { immediate: true },
)
</script>

<template>
  <dialog
    ref="dialog"
    class="m-auto w-[calc(100%-2rem)] max-w-xl rounded-card bg-card p-0 text-ink shadow-card backdrop:bg-inverse/40"
    :aria-label="title"
    @cancel.prevent="emit('close')"
  >
    <div v-if="open" class="p-6">
      <header class="mb-5 flex items-center justify-between gap-4">
        <h2 class="text-lg font-semibold">{{ title }}</h2>
        <button type="button" class="btn-icon" aria-label="Đóng" @click="emit('close')">
          <AppIcon name="close" />
        </button>
      </header>
      <slot />
    </div>
  </dialog>
</template>
