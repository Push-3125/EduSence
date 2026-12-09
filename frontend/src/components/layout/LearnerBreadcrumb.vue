<script setup lang="ts">
import { computed } from 'vue';
import { RouterLink, useRoute } from 'vue-router';
import { useCourse, useCourseChapterDetail } from '../../features/courses/composables';
import { buildLearnerBreadcrumbItems } from './breadcrumbUtils';

const route = useRoute();

const activeCourseId = computed(() => {
  const courseIdParam = route.params.courseId ?? route.params.id;
  return typeof courseIdParam === 'string' ? courseIdParam : undefined;
});

const activeChapterId = computed(() => {
  const chId = route.params.chapterId;
  return typeof chId === 'string' ? chId : undefined;
});

const { data: activeCourse } = useCourse(activeCourseId);
const { data: activeChapter } = useCourseChapterDetail(activeCourseId, activeChapterId);

const items = computed(() =>
  buildLearnerBreadcrumbItems(route.path, {
    courseId: activeCourseId.value,
    courseName: activeCourse.value?.name,
    chapterId: activeChapterId.value,
    chapterIndex: activeChapter.value?.chapter_index,
    chapterTitle: activeChapter.value?.title,
  }),
);
</script>

<template>
  <nav
    aria-label="Breadcrumb"
    class="sticky top-16 z-20 bg-surface/95 backdrop-blur-md border-b border-border"
  >
    <div class="max-w-[var(--page-max-width)] mx-auto px-4 sm:px-7 lg:px-[4.5rem] py-2.5 w-full">
      <ol class="flex items-center gap-1.5 text-xs text-text-muted overflow-x-auto overflow-y-hidden whitespace-nowrap">
        <template v-for="(item, idx) in items" :key="`${item.label}-${idx}`">
          <li v-if="idx > 0" aria-hidden="true" class="shrink-0">/</li>
          <li :class="item.isCurrent ? 'min-w-0' : 'shrink-0'">
            <RouterLink
              v-if="item.to && !item.isCurrent"
              :to="item.to"
              :title="item.title"
              class="hover:text-primary-text transition-colors py-1"
            >
              {{ item.label }}
            </RouterLink>
            <span
              v-else
              :aria-current="item.isCurrent ? 'page' : undefined"
              :title="item.title"
              class="text-text-secondary font-semibold truncate block max-w-[180px] sm:max-w-[360px]"
            >
              {{ item.label }}
            </span>
          </li>
        </template>
      </ol>
    </div>
  </nav>
</template>
