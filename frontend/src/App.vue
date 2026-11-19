<script setup lang="ts">
import { computed, onMounted } from 'vue';
import { useRoute } from 'vue-router';
import { useAuthStore } from './stores/auth';
import ForbiddenPage from './features/common/ForbiddenPage.vue';

const route = useRoute();
const authStore = useAuthStore();

const isForbiddenAdmin = computed(
  () => Boolean(route.meta.requiresAdmin) && authStore.isAuthenticated && authStore.user?.role !== 'admin',
);

onMounted(() => {
  if (!authStore.isInitialized) {
    void authStore.restoreSession();
  }
});
</script>

<template>
  <ForbiddenPage v-if="isForbiddenAdmin" />
  <RouterView v-else />
</template>
