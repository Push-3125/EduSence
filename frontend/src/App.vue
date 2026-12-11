<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue';
import { useRoute } from 'vue-router';
import { useAuthStore } from './stores/auth';
import { useUIStore, type UpgradePromptPayload } from './stores/ui';
import ForbiddenPage from './features/common/ForbiddenPage.vue';
import UpgradePromptModal from './components/ui/UpgradePromptModal.vue';

const route = useRoute();
const authStore = useAuthStore();
const uiStore = useUIStore();

const isForbiddenAdmin = computed(
  () => Boolean(route.meta.requiresAdmin) && authStore.isAuthenticated && authStore.user?.role !== 'admin',
);

const onUpgradePromptEvent = (event: Event) => {
  const detail = (event as CustomEvent<UpgradePromptPayload>).detail;
  if (detail && detail.message) {
    uiStore.showUpgradePrompt(detail);
  }
};

const onRateLimitedEvent = (event: Event) => {
  const detail = (event as CustomEvent<{ title?: string; message?: string }>).detail;
  if (detail && detail.message) {
    uiStore.addToast({
      title: detail.title || 'Thao tác quá nhanh',
      description: detail.message,
      variant: 'warning',
    });
  }
};

onMounted(() => {
  if (!authStore.isInitialized) {
    void authStore.restoreSession();
  }
  window.addEventListener('edusense:upgrade-prompt', onUpgradePromptEvent);
  window.addEventListener('edusense:rate-limited', onRateLimitedEvent);
});

onUnmounted(() => {
  window.removeEventListener('edusense:upgrade-prompt', onUpgradePromptEvent);
  window.removeEventListener('edusense:rate-limited', onRateLimitedEvent);
});
</script>

<template>
  <ForbiddenPage v-if="isForbiddenAdmin" />
  <RouterView v-else />
  <UpgradePromptModal />
</template>
