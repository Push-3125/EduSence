<script setup lang="ts">
import { useRouter } from 'vue-router';
import { Sparkles, ArrowRight } from 'lucide-vue-next';
import Modal from './Modal.vue';
import Button from './Button.vue';
import { useUIStore } from '../../stores/ui';

const router = useRouter();
const uiStore = useUIStore();

const handleClose = () => {
  uiStore.closeUpgradePrompt();
};

const handleGoToPricing = () => {
  uiStore.closeUpgradePrompt();
  void router.push('/pricing');
};
</script>

<template>
  <Modal
    :is-open="Boolean(uiStore.upgradePrompt)"
    :title="uiStore.upgradePrompt?.title || 'Đã đạt giới hạn gói hiện tại'"
    @close="handleClose"
  >
    <div v-if="uiStore.upgradePrompt" class="space-y-4">
      <div class="flex items-start gap-3 p-3.5 rounded-xl bg-primary-container/60 border border-primary-border">
        <Sparkles class="w-5 h-5 text-primary shrink-0 mt-0.5" />
        <p class="text-sm text-text-primary leading-relaxed">
          {{ uiStore.upgradePrompt.message }}
        </p>
      </div>

      <p class="text-xs text-text-secondary">
        Nâng cấp gói <strong>Pro</strong> để mở rộng 300 lượt AI/ngày, 80.000 tokens/ngày, tải tệp tối đa 50 MB (500 trang) và không giới hạn số môn học.
      </p>

      <div class="flex items-center justify-end gap-2.5 pt-2">
        <Button variant="outline" size="sm" @click="handleClose">
          Để sau
        </Button>
        <Button variant="primary" size="sm" @click="handleGoToPricing">
          {{ uiStore.upgradePrompt.ctaLabel || 'Xem gói Pro' }}
          <template #rightIcon>
            <ArrowRight class="w-4 h-4" />
          </template>
        </Button>
      </div>
    </div>
  </Modal>
</template>
