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

onMounted(() => {
  if (!authStore.isInitialized) {
    void authStore.restoreSession();
  }
  window.addEventListener('edusense:upgrade-prompt', onUpgradePromptEvent);
});

onUnmounted(() => {
  window.removeEventListener('edusense:upgrade-prompt', onUpgradePromptEvent);
});
</script>

<template>
  <ForbiddenPage v-if="isForbiddenAdmin" />
  <RouterView v-else />
  <UpgradePromptModal />
</template>
