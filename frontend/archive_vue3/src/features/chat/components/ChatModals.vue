<script setup lang="ts">
import { ref, watch } from 'vue'
import type { Schemas } from '@/api/schema'
import ModalDialog from '@/components/common/ModalDialog.vue'

const props = defineProps<{
  open: boolean
  documents: Schemas['DocumentData'][]
  scope: string[]
  renaming: { id: string; title: string } | null
}>()

const emit = defineEmits<{
  closeScope: []
  updateScope: [next: string[]]
  closeRename: []
  saveRename: [title: string]
}>()

const renameTitle = ref('')

watch(
  () => props.renaming,
  (next) => {
    renameTitle.value = next?.title ?? ''
  },
  { immediate: true },
)

function toggleDoc(current: string[], id: string): void {
  const exists = current.includes(id)
  emit('updateScope', exists ? current.filter((item) => item !== id) : [...current, id])
}
</script>

<template>
  <ModalDialog :open="open" title="Chọn phạm vi tài liệu" size="sm" @close="emit('closeScope')">
    <p v-if="!documents.length" class="text-sm text-ink-2">Chưa có tài liệu nào sẵn sàng cho AI.</p>
    <ul class="max-h-72 space-y-1.5 overflow-y-auto">
      <li v-for="doc in documents" :key="doc.id">
        <label class="flex cursor-pointer items-center gap-3 rounded-field border border-line bg-muted/50 p-2.5 text-sm">
          <input
            type="checkbox"
            :checked="scope.includes(doc.id)"
            class="size-4 accent-primary"
            @change="toggleDoc(scope, doc.id)"
          />
          <span class="min-w-0 truncate">{{ doc.title }}</span>
        </label>
      </li>
    </ul>
    <p class="mt-3 text-xs text-ink-2">Không chọn mục nào để hỏi trên toàn bộ tài liệu đã lập chỉ mục của bạn.</p>
    <div class="mt-4 flex justify-end gap-2.5">
      <button type="button" class="btn btn-muted btn-sm" @click="emit('updateScope', [])">Bỏ chọn tất cả</button>
      <button type="button" class="btn btn-primary btn-sm" @click="emit('closeScope')">Xong</button>
    </div>
  </ModalDialog>

  <ModalDialog :open="Boolean(renaming)" title="Đổi tên cuộc trò chuyện" size="sm" @close="emit('closeRename')">
    <form v-if="renaming" class="space-y-4" @submit.prevent="emit('saveRename', renameTitle)">
      <div>
        <label class="field-label" for="conversation-title">Tên mới</label>
        <input id="conversation-title" v-model="renameTitle" class="field-input" maxlength="255" required />
      </div>
      <div class="flex justify-end gap-2.5">
        <button type="button" class="btn btn-muted" @click="emit('closeRename')">Hủy bỏ</button>
        <button type="submit" class="btn btn-primary">Lưu</button>
      </div>
    </form>
  </ModalDialog>
</template>
