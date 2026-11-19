<script setup lang="ts">
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import { formatRelative } from '@/utils/format'

defineProps<{
  scopedDocuments: Schemas['DocumentData'][]
  conversations: Schemas['ConversationData'][] | null
  activeId: string | null
  loading: boolean
  error: string | null
}>()

defineEmits<{
  select: [id: string]
  rename: [item: { id: string; title: string }]
  remove: [id: string]
  retry: []
}>()
</script>

<template>
  <aside class="space-y-4" aria-label="Thông tin bổ sung">
    <section class="card" aria-labelledby="citation-title">
      <div class="flex items-center gap-2.5 border-b border-line pb-3">
        <span class="flex size-8 items-center justify-center rounded-field bg-primary-soft text-primary">
          <AppIcon name="plagiarism" :size="18" />
        </span>
        <h2 id="citation-title" class="text-sm font-semibold">Đối chiếu tài liệu</h2>
      </div>
      <p class="mt-2.5 text-xs text-ink-2">
        Đoạn văn gốc và số trang chưa khả dụng trên máy chủ. Hãy đối chiếu với danh sách tài liệu trong phạm vi bên dưới.
      </p>
      <p class="mt-3 mb-1.5 text-xs font-semibold tracking-wider text-ink-2 uppercase">
        Tài liệu trong phạm vi ({{ scopedDocuments.length }})
      </p>
      <p v-if="!scopedDocuments.length" class="text-xs text-ink-2">
        Chưa có tài liệu sẵn sàng.
        <RouterLink to="/documents" class="font-medium text-primary-strong hover:underline">Tải lên</RouterLink>
      </p>
      <ul v-else class="max-h-40 space-y-1 overflow-y-auto">
        <li
          v-for="doc in scopedDocuments"
          :key="doc.id"
          class="flex items-center gap-2 rounded-field bg-muted/70 px-2.5 py-1.5 text-xs"
        >
          <AppIcon name="description" :size="15" class="text-primary" />
          <span class="truncate font-medium">{{ doc.title }}</span>
        </li>
      </ul>
    </section>

    <section class="card" aria-labelledby="history-title">
      <h2 id="history-title" class="mb-3 border-b border-line pb-2.5 text-sm font-semibold">Lịch sử trò chuyện</h2>
      <AsyncState
        :loading="loading"
        :error="error"
        :empty="!conversations?.length"
        empty-icon="forum"
        empty-title="Chưa có cuộc trò chuyện"
        :rows="3"
        @retry="$emit('retry')"
      >
        <ul class="max-h-72 space-y-0.5 overflow-y-auto">
          <li
            v-for="item in conversations"
            :key="item.id"
            class="flex items-center rounded-field transition-colors"
            :class="activeId === item.id ? 'bg-primary-soft' : 'hover:bg-muted'"
          >
            <button
              type="button"
              class="min-w-0 flex-1 cursor-pointer p-2 text-left"
              :aria-current="activeId === item.id"
              @click="$emit('select', item.id)"
            >
              <span class="block truncate text-sm font-medium">{{ item.title || 'Cuộc trò chuyện' }}</span>
              <span class="text-xs text-ink-2">{{ formatRelative(item.updated_at) }}</span>
            </button>
            <button
              type="button"
              class="btn-icon btn-icon-sm"
              aria-label="Đổi tên cuộc trò chuyện"
              @click="$emit('rename', { id: item.id, title: item.title ?? '' })"
            >
              <AppIcon name="edit" :size="16" />
            </button>
            <button
              type="button"
              class="btn-icon btn-icon-sm"
              aria-label="Xóa cuộc trò chuyện"
              @click="$emit('remove', item.id)"
            >
              <AppIcon name="delete" :size="16" />
            </button>
          </li>
        </ul>
      </AsyncState>
    </section>
  </aside>
</template>
