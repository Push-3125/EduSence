<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { apiRequest } from '@/api/client'
import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'
import ModalDialog from '@/components/common/ModalDialog.vue'
import { useToast } from '@/composables/useToast'

const props = defineProps<{
  document: Schemas['DocumentData'] | null
}>()

const emit = defineEmits<{
  close: []
  updated: []
}>()

const toast = useToast()
const docTags = ref<Schemas['TagData'][]>([])
const allTags = ref<Schemas['TagData'][]>([])
const newTag = ref('')
const busy = ref(false)

const unusedTags = computed(() =>
  allTags.value.filter((tag) => !docTags.value.some((mine) => mine.id === tag.id)),
)

async function loadTags(): Promise<void> {
  if (!props.document) return
  try {
    const [mine, all] = await Promise.all([
      apiRequest('/api/v1/documents/{document_id}/tags', 'get', {
        path: { document_id: props.document.id },
      }),
      apiRequest('/api/v1/tags', 'get'),
    ])
    docTags.value = mine.data.items
    allTags.value = all.data.items
  } catch (caught) {
    toast.error(caught)
  }
}

watch(
  () => props.document,
  (doc) => {
    newTag.value = ''
    if (doc) void loadTags()
  },
  { immediate: true },
)

async function addTag(name: string): Promise<void> {
  if (!props.document || !name.trim() || busy.value) return
  busy.value = true
  try {
    await apiRequest('/api/v1/documents/{document_id}/tags', 'post', {
      path: { document_id: props.document.id },
      body: { name: name.trim() },
    })
    newTag.value = ''
    await loadTags()
    emit('updated')
  } catch (caught) {
    toast.error(caught)
  } finally {
    busy.value = false
  }
}

async function removeTag(tagId: string): Promise<void> {
  if (!props.document) return
  try {
    await apiRequest('/api/v1/documents/{document_id}/tags/{tag_id}', 'delete', {
      path: { document_id: props.document.id, tag_id: tagId },
    })
    await loadTags()
    emit('updated')
  } catch (caught) {
    toast.error(caught)
  }
}

async function deleteTagEverywhere(tagId: string): Promise<void> {
  try {
    await apiRequest('/api/v1/tags/{tag_id}', 'delete', { path: { tag_id: tagId } })
    await loadTags()
    emit('updated')
  } catch (caught) {
    toast.error(caught)
  }
}
</script>

<template>
  <ModalDialog :open="Boolean(document)" :title="`Thẻ của ${document?.title ?? ''}`" size="sm" @close="emit('close')">
    <p v-if="!docTags.length" class="text-sm text-ink-2">Tài liệu chưa có thẻ.</p>
    <ul class="flex flex-wrap gap-2">
      <li v-for="tag in docTags" :key="tag.id" class="chip">
        {{ tag.name }}
        <button type="button" class="cursor-pointer" :aria-label="`Gỡ thẻ ${tag.name}`" @click="removeTag(tag.id)">
          <AppIcon name="close" :size="14" />
        </button>
      </li>
    </ul>

    <form class="mt-4 flex gap-2" @submit.prevent="addTag(newTag)">
      <label class="sr-only" for="new-tag">Thẻ mới</label>
      <input id="new-tag" v-model="newTag" class="field-input" placeholder="Thêm thẻ mới..." maxlength="50" />
      <button type="submit" class="btn btn-primary" :disabled="busy || !newTag.trim()">Thêm</button>
    </form>

    <template v-if="unusedTags.length">
      <p class="mt-4 mb-2 text-xs font-medium text-ink-2">Thẻ đã có sẵn</p>
      <ul class="flex flex-wrap gap-2">
        <li v-for="tag in unusedTags" :key="tag.id" class="chip chip-muted">
          <button type="button" class="cursor-pointer" @click="addTag(tag.name)">{{ tag.name }}</button>
          <button
            type="button"
            class="cursor-pointer"
            :aria-label="`Xóa hẳn thẻ ${tag.name}`"
            @click="deleteTagEverywhere(tag.id)"
          >
            <AppIcon name="close" :size="14" />
          </button>
        </li>
      </ul>
    </template>
  </ModalDialog>
</template>
