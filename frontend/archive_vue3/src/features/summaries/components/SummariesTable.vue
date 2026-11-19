<script setup lang="ts">
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import RowMenu from '@/components/common/RowMenu.vue'
import { formatRelative } from '@/utils/format'
import { SUMMARY_TYPE_LABELS } from '@/utils/labels'

defineProps<{
  summaries: Schemas['SummaryDTO'][]
  generating: boolean
  jobProgress: number
  selectedDocTitle?: string
  summaryType: string
  documentOf: (summary: Schemas['SummaryDTO']) => Schemas['DocumentData'] | undefined
  courseName: (id?: string | null) => string
}>()

defineEmits<{
  open: [summary: Schemas['SummaryDTO']]
  download: [summary: Schemas['SummaryDTO']]
  remove: [summary: Schemas['SummaryDTO']]
}>()

function wordCount(content: string): number {
  return content.trim().split(/\s+/).filter(Boolean).length
}
</script>

<template>
  <div class="card overflow-x-auto !p-0">
    <table class="data-table min-w-[740px]">
      <thead>
        <tr>
          <th scope="col">Tên tài liệu & học phần</th>
          <th scope="col">Khối lượng</th>
          <th scope="col">Trạng thái</th>
          <th scope="col" class="text-right">Thao tác</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="generating">
          <td>
            <p class="font-semibold">{{ selectedDocTitle }}</p>
            <p class="text-xs text-ink-2">{{ SUMMARY_TYPE_LABELS[summaryType] }}</p>
          </td>
          <td>
            <p class="mb-1 text-xs font-medium text-primary">Đang trích xuất...</p>
            <ProgressBar :value="jobProgress" label="Tiến độ tóm tắt" />
          </td>
          <td>
            <span class="chip chip-info"><span class="size-1.5 rounded-full bg-primary" />Đang xử lý...</span>
          </td>
          <td />
        </tr>
        <tr v-for="summary in summaries" :key="summary.id">
          <td>
            <div class="flex items-center gap-3">
              <span class="flex size-9 shrink-0 items-center justify-center rounded-field bg-primary-soft text-primary">
                <AppIcon name="description" :size="18" />
              </span>
              <div class="min-w-0">
                <p class="max-w-xs truncate font-semibold">{{ documentOf(summary)?.title }}</p>
                <p class="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-ink-2">
                  <span v-if="courseName(documentOf(summary)?.course_id)" class="chip chip-muted">
                    {{ courseName(documentOf(summary)?.course_id) }}
                  </span>
                  <span>Tạo {{ formatRelative(summary.created_at) }}</span>
                </p>
              </div>
            </div>
          </td>
          <td class="tabular-nums">
            <p class="font-medium">{{ wordCount(summary.content) }} từ</p>
            <p class="text-xs text-ink-2">{{ SUMMARY_TYPE_LABELS[summary.summary_type] ?? summary.summary_type }}</p>
          </td>
          <td>
            <span class="chip chip-success">Đã hoàn thành</span>
          </td>
          <td>
            <div class="flex items-center justify-end gap-1.5">
              <button type="button" class="btn btn-soft btn-sm" @click="$emit('open', summary)">
                <AppIcon name="menu_book" :size="16" />Đọc
              </button>
              <button
                type="button"
                class="btn-icon btn-icon-sm"
                :aria-label="`Tải bản tóm tắt ${documentOf(summary)?.title ?? ''}`"
                @click="$emit('download', summary)"
              >
                <AppIcon name="download" :size="18" />
              </button>
              <RowMenu :label="`Thao tác với bản tóm tắt ${documentOf(summary)?.title ?? ''}`">
                <button type="button" class="text-danger" @click="$emit('remove', summary)">
                  <AppIcon name="delete" :size="18" />Xóa bản tóm tắt
                </button>
              </RowMenu>
            </div>
          </td>
        </tr>
        <tr v-if="!summaries.length && !generating">
          <td colspan="4" class="text-center text-ink-2">Không có bản tóm tắt phù hợp.</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
