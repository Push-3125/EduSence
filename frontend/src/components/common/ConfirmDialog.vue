<script setup lang="ts">
import ModalDialog from './ModalDialog.vue'

withDefaults(
  defineProps<{
    open: boolean
    title: string
    message: string
    confirmLabel?: string
    busy?: boolean
  }>(),
  { confirmLabel: 'Xóa', busy: false },
)

defineEmits<{ confirm: []; close: [] }>()
</script>

<template>
  <ModalDialog :open="open" :title="title" @close="$emit('close')">
    <p class="text-sm text-ink-2">{{ message }}</p>
    <slot />
    <div class="mt-6 flex justify-end gap-3">
      <button type="button" class="btn btn-muted" @click="$emit('close')">Hủy bỏ</button>
      <button type="button" class="btn btn-danger" :disabled="busy" @click="$emit('confirm')">
        {{ busy ? 'Đang xử lý...' : confirmLabel }}
      </button>
    </div>
  </ModalDialog>
</template>
