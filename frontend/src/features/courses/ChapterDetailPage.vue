<script setup lang="ts">
import { computed, ref } from 'vue';
import { RouterLink, useRoute } from 'vue-router';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Layers,
  RotateCw,
  Sparkles,
} from 'lucide-vue-next';
import AIMarkdown from '../../components/ui/AIMarkdown.vue';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import Card from '../../components/ui/Card.vue';
import InlineSummaryEditor from '../../components/ui/InlineSummaryEditor.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import {
  useCourseChapterDetail,
  useCourseChapters,
  useUpdateChapterSummary,
} from './composables';

const route = useRoute();
const uiStore = useUIStore();

const courseId = computed(() => (typeof route.params.courseId === 'string' ? route.params.courseId : undefined));
const chapterId = computed(() => (typeof route.params.chapterId === 'string' ? route.params.chapterId : undefined));

const {
  data: chapter,
  isLoading,
  isError,
  refetch,
} = useCourseChapterDetail(courseId, chapterId);

const { data: chapterListData } = useCourseChapters(courseId);
const updateChapterSummaryMutation = useUpdateChapterSummary();
const saveSummaryError = ref<string | null>(null);

const chapters = computed(() => chapterListData.value?.items ?? []);

const chapterSummaryContent = computed(
  () => chapter.value?.detailed_summary ?? chapter.value?.content ?? '',
);
const keyTopics = computed(() => (Array.isArray(chapter.value?.key_topics) ? chapter.value!.key_topics : []));
const keyConcepts = computed(() => (Array.isArray(chapter.value?.key_concepts) ? chapter.value!.key_concepts : []));

const handleSaveChapterSummary = (newContent: string) => {
  if (!chapter.value) return;
  saveSummaryError.value = null;
  updateChapterSummaryMutation.mutate(
    {
      courseId: chapter.value.course_id,
      chapterId: chapterId.value || chapter.value.id,
      content: newContent,
    },
    {
      onSuccess: () => {
        uiStore.addToast({
          title: 'Đã lưu tóm tắt chương',
          description:
            'Nội dung chương đã được cập nhật. Các luồng sinh bài tập, đề thi và gợi ý ôn tập sẽ dùng bản mới nhất này.',
          variant: 'success',
        });
      },
      onError: (err) => {
        saveSummaryError.value =
          err instanceof Error && err.message
            ? err.message
            : 'Không thể lưu tóm tắt chương. Vui lòng thử lại.';
      },
    },
  );
};

const currentIdxInList = computed(() =>
  chapter.value ? chapters.value.findIndex((c) => c.id === chapter.value!.id) : -1,
);
const prevChapter = computed(() =>
  currentIdxInList.value > 0 ? chapters.value[currentIdxInList.value - 1] : null,
);
const nextChapter = computed(() =>
  currentIdxInList.value >= 0 && currentIdxInList.value < chapters.value.length - 1
    ? chapters.value[currentIdxInList.value + 1]
    : null,
);

const pageRangeLabel = computed(() => {
  const ch = chapter.value;
  if (!ch || ch.start_page == null) return null;
  if (ch.end_page != null && ch.end_page !== ch.start_page) {
    return `Trang ${ch.start_page}–${ch.end_page}`;
  }
  return `Trang ${ch.start_page}`;
});
</script>

<template>
  <!-- Loading Skeleton -->
  <div v-if="isLoading" class="max-w-[800px] mx-auto space-y-6 py-2">
    <Skeleton class-name="h-6 w-48" />
    <Skeleton class-name="h-40 w-full rounded-2xl" />
    <Skeleton class-name="h-72 w-full rounded-2xl" />
    <Skeleton class-name="h-44 w-full rounded-2xl" />
  </div>

  <!-- Error State -->
  <div v-else-if="isError || !chapter" class="max-w-[800px] mx-auto py-6">
    <Card class="p-8 text-center space-y-4 border-error-border">
      <AlertCircle class="w-10 h-10 text-error mx-auto" aria-hidden="true" />
      <div class="space-y-1">
        <h1 class="text-lg font-semibold text-text-primary">
          Không thể tải nội dung chương học
        </h1>
        <p class="text-sm text-text-secondary">
          Chương không tồn tại, bạn chưa có quyền truy cập hoặc kết nối tạm thời gián đoạn.
        </p>
      </div>
      <div class="flex flex-wrap items-center justify-center gap-3 pt-2">
        <Button variant="outline" size="md" @click="refetch()">
          <template #leftIcon>
            <RotateCw class="w-4 h-4" />
          </template>
          Thử lại
        </Button>
        <RouterLink :to="courseId ? `/courses/${courseId}` : '/courses'">
          <Button variant="primary" size="md">
            <template #leftIcon>
              <ArrowLeft class="w-4 h-4" />
            </template>
            Quay lại môn học
          </Button>
        </RouterLink>
      </div>
    </Card>
  </div>

  <!-- Chapter Detail -->
  <article v-else class="max-w-[800px] mx-auto space-y-6 pb-8">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <RouterLink
        :to="`/courses/${chapter.course_id}`"
        class="inline-flex items-center gap-2 min-h-[44px] sm:min-h-[36px] text-sm font-medium text-primary-text hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-lg px-1"
      >
        <ArrowLeft class="w-4 h-4" aria-hidden="true" />
        <span>Quay lại {{ chapter.course_title || 'Chi tiết môn học' }}</span>
      </RouterLink>

      <RouterLink
        :to="`/chat?course_id=${chapter.course_id}&chapter_id=${chapter.id}&chapter_index=${chapter.chapter_index}&chapter_title=${encodeURIComponent(chapter.title)}`"
      >
        <Button variant="secondary" size="sm">
          <template #leftIcon>
            <Sparkles class="w-4 h-4" />
          </template>
          Hỏi AI về chương này
        </Button>
      </RouterLink>
    </div>

    <!-- Chapter Header -->
    <Card class="space-y-3">
      <div class="flex flex-wrap items-center gap-2">
        <Badge variant="lavender">Chương {{ chapter.chapter_index }}</Badge>
        <Badge variant="neutral">
          {{ chapter.source_mode === 'textbook_toc' ? 'Mục lục giáo trình' : 'Bài giảng' }}
        </Badge>
        <Badge v-if="pageRangeLabel" variant="neutral">{{ pageRangeLabel }}</Badge>
      </div>

      <h1 class="text-xl sm:text-2xl font-bold text-text-primary leading-snug">
        {{ chapter.title }}
      </h1>

      <p v-if="chapter.short_description" class="text-sm sm:text-base text-text-secondary leading-relaxed">
        {{ chapter.short_description }}
      </p>
    </Card>

    <!-- Detailed Summary (Inline Editable) -->
    <InlineSummaryEditor
      :content="chapterSummaryContent"
      :is-edited="Boolean(chapter.is_edited)"
      :updated-at="chapter.updated_at"
      :is-saving="updateChapterSummaryMutation.isPending.value"
      :error-message="saveSummaryError"
      title="Tóm tắt chi tiết kiến thức"
      ai-badge-label="AI Cached"
      empty-placeholder="Chương này chưa có nội dung tóm tắt chi tiết. Bấm Chỉnh sửa để biên soạn trực tiếp bằng Markdown."
      @save="handleSaveChapterSummary"
      @cancel="saveSummaryError = null"
    />

    <!-- Key Topics -->
    <Card v-if="keyTopics.length > 0" class="space-y-3">
      <div class="flex items-center gap-2">
        <Layers class="w-5 h-5 text-primary-text shrink-0" aria-hidden="true" />
        <h2 class="text-base font-semibold text-text-primary">
          Chủ đề trọng tâm ({{ keyTopics.length }})
        </h2>
      </div>
      <div class="flex flex-wrap gap-2">
        <span
          v-for="(topic, idx) in keyTopics"
          :key="`${topic}-${idx}`"
          class="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-surface-container text-text-secondary border border-border"
        >
          #{{ topic }}
        </span>
      </div>
    </Card>

    <!-- Key Concepts -->
    <Card v-if="keyConcepts.length > 0" class="space-y-4">
      <div class="pb-3 border-b border-border">
        <h2 class="text-base font-semibold text-text-primary">
          Khái niệm cốt lõi ({{ keyConcepts.length }})
        </h2>
        <p class="text-xs text-text-muted mt-0.5">
          Định nghĩa và thuật ngữ quan trọng cần ghi nhớ trong chương
        </p>
      </div>
      <div class="space-y-3">
        <div
          v-for="(item, idx) in keyConcepts"
          :key="`${item.concept || item.term || idx}-${idx}`"
          class="p-4 rounded-xl bg-primary-container/60 border border-primary-border space-y-1.5"
        >
          <h3 class="text-sm font-semibold text-on-primary-container">
            {{ item.concept || item.term || `Khái niệm ${idx + 1}` }}
          </h3>
          <div class="text-sm text-text-primary leading-relaxed">
            <AIMarkdown :content="item.definition || 'Chưa có mô tả chi tiết.'" />
          </div>
        </div>
      </div>
    </Card>

    <!-- Previous / Next Chapter Navigation -->
    <nav
      v-if="prevChapter || nextChapter"
      aria-label="Điều hướng chương"
      class="flex items-center justify-between gap-3 pt-2"
    >
      <RouterLink
        v-if="prevChapter"
        :to="`/courses/${chapter.course_id}/chapters/${prevChapter.id}`"
        class="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-surface border border-border hover:border-primary transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <ArrowLeft class="w-4 h-4 text-primary-text shrink-0" aria-hidden="true" />
        <span class="text-sm font-semibold text-text-primary">Chương trước</span>
      </RouterLink>
      <div v-else />

      <RouterLink
        v-if="nextChapter"
        :to="`/courses/${chapter.course_id}/chapters/${nextChapter.id}`"
        class="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-surface border border-border hover:border-primary transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <span class="text-sm font-semibold text-text-primary">Chương tiếp theo</span>
        <ArrowRight class="w-4 h-4 text-primary-text shrink-0" aria-hidden="true" />
      </RouterLink>
      <div v-else />
    </nav>
  </article>
</template>
