<script setup lang="ts">
import { AlertTriangle } from 'lucide-vue-next';
import Modal from './Modal.vue';
import Button from './Button.vue';

withDefaults(
  defineProps<{
    isOpen: boolean;
    title: string;
    description: string;
    confirmLabel?: string;
    cancelLabel?: string;
    isDanger?: boolean;
    isLoading?: boolean;
  }>(),
  {
    confirmLabel: 'Xác nhận',
    cancelLabel: 'Hủy',
    isDanger: true,
    isLoading: false,
  },
);

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'confirm'): void;
}>();
</script>

<template>
  <Modal
    :is-open="isOpen"
    :title="title"
    max-width-class="max-w-md"
    @close="emit('close')"
  >
    <div class="flex items-start gap-3.5">
      <AlertTriangle class="w-8 h-8 text-red-600 shrink-0 mt-0.5" :stroke-width="2.2" aria-hidden="true" />
      <p class="text-sm text-[#334155] leading-relaxed pt-1">{{ description }}</p>
    </div>

    <template #footer>
      <Button variant="outline" :disabled="isLoading" @click="emit('close')">
        {{ cancelLabel }}
      </Button>
      <Button
        :variant="isDanger ? 'danger' : 'primary'"
        :is-loading="isLoading"
        @click="emit('confirm')"
      >
        {{ confirmLabel }}
      </Button>
    </template>
  </Modal>
</template>
