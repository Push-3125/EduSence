<script setup lang="ts">
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'

defineProps<{ item: Schemas['StudyPlanItemDTO'] }>()
defineEmits<{ complete: []; reopen: []; accept: []; dismiss: [] }>()
</script>

<template>
  <li class="flex flex-wrap items-center gap-3 rounded-field bg-muted p-3.5" :class="item.status === 'dismissed' ? 'opacity-60' : ''">
    <button
      type="button"
      class="flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-full border-2 border-primary-tint hover:border-primary disabled:cursor-not-allowed"
      :class="item.status === 'completed' ? '!border-primary bg-primary text-on-primary' : 'bg-card'"
      :aria-label="item.status === 'completed' ? `Mở lại: ${item.title}` : `Hoàn thành: ${item.title}`"
      :disabled="item.status === 'dismissed'"
      @click="item.status === 'completed' ? $emit('reopen') : $emit('complete')"
    >
      <AppIcon v-if="item.status === 'completed'" name="check" :size="16" />
    </button>
    <div class="min-w-0 flex-1 basis-56">
      <p class="font-medium" :class="item.status === 'completed' ? 'text-ink-2 line-through' : ''">{{ item.title }}</p>
      <p class="mt-1 flex flex-wrap items-center gap-2 text-xs text-ink-2"><slot /></p>
    </div>
    <template v-if="item.status === 'pending'">
      <button type="button" class="btn btn-soft !min-h-8 !px-3 !text-xs" @click="$emit('accept')">Chấp nhận</button>
      <button type="button" class="btn btn-muted !min-h-8 !px-3 !text-xs" @click="$emit('dismiss')">Bỏ qua</button>
    </template>
    <slot v-else name="aside" />
  </li>
</template>
