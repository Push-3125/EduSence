<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import AppIcon from './AppIcon.vue'

const props = withDefaults(
  defineProps<{
    open: boolean
    title: string
    size?: 'sm' | 'md' | 'lg'
  }>(),
  { size: 'md' },
)
const emit = defineEmits<{ close: [] }>()

const dialog = ref<HTMLDialogElement | null>(null)

const sizeClass = computed(() => {
  if (props.size === 'sm') return 'max-w-md'
  if (props.size === 'lg') return 'max-w-2xl'
  return 'max-w-xl'
})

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
    class="m-auto w-[calc(100%-2rem)] rounded-card border border-line bg-card p-0 text-ink shadow-card backdrop:bg-inverse/40"
    :class="sizeClass"
    :aria-label="title"
    @cancel.prevent="emit('close')"
  >
    <div v-if="open" class="p-5 sm:p-6">
      <header class="mb-4 flex items-center justify-between gap-4 border-b border-line pb-3">
        <h2 class="text-base font-semibold tracking-tight">{{ title }}</h2>
        <button type="button" class="btn-icon btn-icon-sm" aria-label="Đóng" @click="emit('close')">
          <AppIcon name="close" :size="18" />
        </button>
      </header>
      <slot />
    </div>
  </dialog>
</template>
