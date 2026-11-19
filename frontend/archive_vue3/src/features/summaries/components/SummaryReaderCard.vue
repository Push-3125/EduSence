<script setup lang="ts">
import { computed } from 'vue'

import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import { formatTime } from '@/utils/format'
import { SUMMARY_TYPE_LABELS } from '@/utils/labels'
import { parseSummary } from '@/utils/summary'

const props = defineProps<{
  summary: Schemas['SummaryDTO']
  documentTitle?: string
}>()

defineEmits<{
  copy: []
  download: [summary: Schemas['SummaryDTO']]
}>()

const blocks = computed(() => parseSummary(props.summary.content ?? ''))
</script>

<template>
  <section class="card mt-6" aria-labelledby="summary-preview">
    <div class="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
      <div class="flex min-w-0 items-center gap-3">
        <span class="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-primary-soft text-primary">
          <AppIcon name="description" :size="22" />
        </span>
        <div class="min-w-0">
          <h2 id="summary-preview" class="flex flex-wrap items-center gap-2 text-base font-extrabold text-ink">
            <span class="truncate">{{ documentTitle ?? 'Tài liệu' }}</span>
            <span class="chip chip-muted">Bản xem trước</span>
          </h2>
          <p class="text-xs font-semibold text-ink-2">
            Hoàn thành lúc {{ formatTime(summary.created_at) }} •
            {{ SUMMARY_TYPE_LABELS[summary.summary_type] ?? summary.summary_type }}
          </p>
        </div>
      </div>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="btn btn-muted btn-sm" @click="$emit('copy')">
          <AppIcon name="content_copy" :size="16" />Sao chép
        </button>
        <button type="button" class="btn btn-primary btn-sm" @click="$emit('download', summary)">
          <AppIcon name="download" :size="16" />Tải .txt
        </button>
      </div>
    </div>

    <div class="mt-4 space-y-3 rounded-2xl border-2 border-line bg-muted/40 p-6 text-sm leading-relaxed">
      <template v-for="(block, index) in blocks" :key="index">
        <h3
          v-if="block.kind === 'heading'"
          class="flex items-center gap-2 pt-2 text-xs font-extrabold tracking-wider text-ink uppercase first:pt-0"
        >
          <AppIcon name="checklist" :size="18" class="text-primary" />{{ block.text }}
        </h3>
        <p v-else-if="block.kind === 'bullet'" class="flex gap-2.5 font-medium text-ink-2">
          <span class="mt-2 size-2 shrink-0 rounded-full bg-primary" aria-hidden="true" />{{ block.text }}
        </p>
        <p v-else class="font-medium text-ink-2">{{ block.text }}</p>
      </template>
    </div>
  </section>
</template>
