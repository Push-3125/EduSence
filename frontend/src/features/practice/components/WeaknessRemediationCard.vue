<script setup lang="ts">
import { computed, ref } from 'vue';
import { RouterLink } from 'vue-router';
import { AlertTriangle, BookOpen, CalendarPlus, Sparkles } from 'lucide-vue-next';
import Badge from '../../../components/ui/Badge.vue';
import Button from '../../../components/ui/Button.vue';
import Card from '../../../components/ui/Card.vue';
import { useUIStore } from '../../../stores/ui';
import { useSyncWeaknessesToStudyPlan, useWeaknesses } from '../composables';

const props = withDefaults(
  defineProps<{
    courseId?: string | null;
    title?: string;
    compact?: boolean;
  }>(),
  {
    courseId: null,
    title: 'Phần kiến thức cần củng cố & Ôn bù 70/30',
    compact: false,
  },
);

const uiStore = useUIStore();
const { data: weaknessList, isLoading } = useWeaknesses(() => props.courseId ?? undefined);
const syncMutation = useSyncWeaknessesToStudyPlan();
const syncingCourseId = ref<string | null>(null);

// Audit #45: render weak items for ALL courses that have weaknesses, not just the first course
const coursesWithWeaknesses = computed(() =>
  (weaknessList.value ?? []).filter(
    (item) => item.weak_chapters.length > 0 || item.weak_clos.length > 0,
  ),
);

const handleSyncStudyPlan = (courseId: string, courseName: string) => {
  if (syncingCourseId.value) return;
  syncingCourseId.value = courseId;
  syncMutation.mutate(courseId, {
    onSuccess: (res) => {
      uiStore.addToast({
        title: 'Đã đồng bộ lên Kế hoạch học tập',
        description:
          res.items_added > 0
            ? `Đã đẩy ${res.items_added} chặng ôn bù môn "${courseName}" lên đầu kế hoạch đang hoạt động.`
            : `Các chặng ôn bù môn "${courseName}" đã có sẵn trong kế hoạch đang hoạt động.`,
        variant: 'success',
      });
    },
    onError: (err) => {
      uiStore.addToast({
        title: 'Đồng bộ Study Plan thất bại',
        description: err instanceof Error ? err.message : 'Vui lòng thử lại sau.',
        variant: 'error',
      });
    },
    onSettled: () => {
      syncingCourseId.value = null;
    },
  });
};
</script>

<template>
  <Card
    v-if="!isLoading && coursesWithWeaknesses.length > 0"
    :class="`${compact ? 'p-4' : 'p-5 sm:p-6'} rounded-2xl border-warning-border bg-warning-container/25 space-y-4`"
  >
    <div class="flex items-start gap-3">
      <AlertTriangle class="w-5 h-5 text-warning shrink-0 mt-0.5" aria-hidden="true" />
      <div class="min-w-0 flex-1">
        <h2 class="text-sm sm:text-base font-extrabold text-text-primary">
          {{ title }}
        </h2>
        <p class="text-xs text-text-secondary mt-0.5">
          Gợi ý cá nhân hóa dựa trên lịch sử chấm bài (điểm trọng số &lt; 60%, cần đạt ≥ 75% để gỡ nhãn yếu).
        </p>
      </div>
    </div>

    <div class="space-y-4">
      <div
        v-for="courseItem in coursesWithWeaknesses"
        :key="courseItem.course_id"
        class="p-4 rounded-xl bg-surface border border-border space-y-3"
      >
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div class="min-w-0">
            <h3 class="text-sm font-bold text-text-primary truncate">
              {{ courseItem.course_name }}
            </h3>
            <p
              v-if="courseItem.remediation_summary"
              class="text-xs text-text-secondary mt-0.5 leading-relaxed"
            >
              {{ courseItem.remediation_summary }}
            </p>
          </div>

          <div class="flex flex-wrap items-center gap-2 shrink-0">
            <Button
              variant="outline"
              size="sm"
              :is-loading="syncingCourseId === courseItem.course_id"
              @click="handleSyncStudyPlan(courseItem.course_id, courseItem.course_name)"
            >
              <template #leftIcon>
                <CalendarPlus class="w-3.5 h-3.5" />
              </template>
              Đẩy lên Study Plan
            </Button>

            <!-- Mục 3.2: navigates to Công cụ AI → Luyện tập with 70/30 mode & weak chapters prefilled -->
            <RouterLink
              v-if="courseItem.recommended_practice_url"
              :to="courseItem.recommended_practice_url"
            >
              <Button variant="primary" size="sm">
                <template #leftIcon>
                  <Sparkles class="w-3.5 h-3.5" />
                </template>
                Ôn bù 70/30
              </Button>
            </RouterLink>
          </div>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          <div
            v-for="item in [...courseItem.weak_chapters, ...courseItem.weak_clos].slice(0, 6)"
            :key="`${item.target_type}-${item.chapter_id || item.clo_id}`"
            class="p-3 rounded-xl bg-surface-container-low border border-border flex items-center justify-between gap-3"
          >
            <div class="min-w-0">
              <div class="flex items-center gap-1.5 flex-wrap">
                <Badge variant="danger">{{ item.weighted_score_pct.toFixed(0) }}%</Badge>
                <Badge variant="neutral">
                  {{ item.target_type === 'clo' ? 'CLO' : 'Chương' }} · {{ item.questions_answered }} câu
                </Badge>
              </div>
              <p class="text-xs font-semibold text-text-primary mt-1 truncate">
                {{ item.topic_name }}
              </p>
            </div>
            <RouterLink
              :to="item.summary_url"
              class="inline-flex items-center gap-1 text-xs font-semibold text-primary-text hover:underline shrink-0"
            >
              <BookOpen class="w-3.5 h-3.5" aria-hidden="true" />
              <span>Ôn tóm tắt</span>
            </RouterLink>
          </div>
        </div>
      </div>
    </div>
  </Card>
</template>
