<script setup lang="ts">
import { computed } from 'vue';
import { RouterLink } from 'vue-router';
import { BookOpen, FileText, X } from 'lucide-vue-next';
import type { CitationItem } from '../../types';
import { cleanDocumentTitle } from './suggestedPromptsUtils';

const props = withDefaults(
  defineProps<{
    messageId: string;
    citations: CitationItem[];
    activeCitationKey: string | null;
    effectiveCourseId?: string | null;
    forceExpandVerbatim?: boolean;
  }>(),
  {
    effectiveCourseId: null,
    forceExpandVerbatim: false,
  },
);

const emit = defineEmits<{
  (e: 'toggle-citation', citationKey: string): void;
  (e: 'close-citation'): void;
}>();

const courseTarget = computed(() =>
  props.effectiveCourseId ? `/courses/${props.effectiveCourseId}` : '/documents',
);

const getCitationKey = (c: CitationItem, idx: number) => `${props.messageId}-${c.chunk_id}-${idx}`;
const getShortTitle = (title: string) => cleanDocumentTitle(title) || title;
const getRelevancePct = (score?: number | null) =>
  typeof score === 'number' && score > 0 ? Math.round(score * 100) : null;
</script>

<template>
  <div v-if="citations && citations.length > 0" class="mt-3 pt-2.5 border-t border-border space-y-2">
    <div class="flex items-center gap-1.5 text-[11px] font-semibold text-text-secondary">
      <BookOpen class="w-3.5 h-3.5 text-primary-text shrink-0" aria-hidden="true" />
      <span>
        {{
          forceExpandVerbatim
            ? `Đoạn trích nguyên văn để tự đối chiếu (${citations.length})`
            : `Nguồn trích dẫn (${citations.length})`
        }}
      </span>
    </div>

    <div
      v-if="forceExpandVerbatim"
      data-testid="verbatim-source-passages"
      class="space-y-2"
    >
      <div
        v-for="(c, idx) in citations"
        :key="`verbatim-${getCitationKey(c, idx)}`"
        class="p-2.5 rounded-xl bg-surface-container-low border border-error-border text-xs space-y-1.5"
      >
        <div class="flex items-center justify-between gap-2 flex-wrap">
          <span class="font-bold text-text-primary">
            [{{ c.citation_order ?? idx + 1 }}] {{ getShortTitle(c.document_title) }}
          </span>
          <div class="flex items-center gap-1.5">
            <span
              v-if="c.page_number"
              class="px-2 py-0.5 rounded-full bg-primary-container text-on-primary-container border border-primary-border text-[11px] font-semibold tabular-nums"
            >
              Trang {{ c.page_number }}
            </span>
            <span
              v-if="getRelevancePct(c.relevance_score) !== null"
              class="text-[11px] font-mono text-text-muted tabular-nums"
            >
              Khớp {{ getRelevancePct(c.relevance_score) }}%
            </span>
          </div>
        </div>
        <blockquote
          v-if="c.excerpt"
          class="pl-2.5 border-l-2 border-error italic text-text-secondary leading-relaxed whitespace-pre-wrap"
        >
          &ldquo;{{ c.excerpt }}&rdquo;
        </blockquote>
      </div>
    </div>

    <div v-else class="flex flex-wrap items-center gap-2">
      <button
        v-for="(c, idx) in citations"
        :key="getCitationKey(c, idx)"
        type="button"
        :aria-expanded="activeCitationKey === getCitationKey(c, idx)"
        :aria-controls="`citation-popover-${getCitationKey(c, idx)}`"
        :class="`relative inline-flex items-center justify-center gap-1 h-6 min-w-[44px] px-2.5 rounded-full text-[11px] font-semibold border transition-colors cursor-pointer after:content-[''] after:absolute after:-inset-y-2.5 after:-inset-x-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-surface ${
          activeCitationKey === getCitationKey(c, idx)
            ? 'bg-purple-200 dark:bg-purple-850 border-primary text-on-primary-container'
            : 'bg-primary-container border-primary-border text-on-primary-container hover:bg-purple-200 dark:hover:bg-purple-850'
        }`"
        @click="emit('toggle-citation', getCitationKey(c, idx))"
      >
        <span class="tabular-nums shrink-0">[{{ c.citation_order ?? idx + 1 }}]</span>
        <span class="max-w-[140px] sm:max-w-[190px] truncate">{{ getShortTitle(c.document_title) }}</span>
        <span v-if="c.page_number" class="tabular-nums shrink-0 opacity-85">· Tr. {{ c.page_number }}</span>
      </button>
    </div>

    <template v-for="(c, idx) in citations" :key="`preview-${getCitationKey(c, idx)}`">
      <div
        v-if="!forceExpandVerbatim && activeCitationKey === getCitationKey(c, idx)"
        :id="`citation-popover-${getCitationKey(c, idx)}`"
        role="region"
        :aria-label="`Chi tiết trích dẫn từ ${getShortTitle(c.document_title)}`"
        class="relative z-60 mt-2 p-3 rounded-xl bg-surface-elevated border border-primary-border shadow-[var(--elevation-popover)] text-xs space-y-2"
      >
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0 flex items-center gap-1.5 flex-wrap">
            <FileText class="w-3.5 h-3.5 text-primary-text shrink-0" aria-hidden="true" />
            <span class="font-bold text-text-primary break-words">
              [{{ c.citation_order ?? idx + 1 }}] {{ getShortTitle(c.document_title) }}
            </span>
            <span
              v-if="c.page_number"
              class="px-2 py-0.5 rounded-full bg-primary-container text-on-primary-container border border-primary-border text-[11px] font-semibold tabular-nums"
            >
              Trang {{ c.page_number }}
            </span>
          </div>
          <button
            type="button"
            aria-label="Đóng trích dẫn"
            class="relative min-w-[32px] min-h-[32px] max-lg:after:content-[''] max-lg:after:absolute max-lg:after:-inset-1.5 flex items-center justify-center rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-container-low focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary cursor-pointer shrink-0"
            @click="emit('close-citation')"
          >
            <X class="w-3.5 h-3.5" aria-hidden="true" />
          </button>
        </div>

        <p
          v-if="c.excerpt"
          class="text-text-secondary leading-relaxed whitespace-pre-wrap bg-surface-container-low p-2.5 rounded-lg border border-border"
        >
          {{ c.excerpt }}
        </p>
        <p v-else class="text-text-muted italic">
          Nguồn đối chiếu trực tiếp từ tài liệu học phần.
        </p>

        <div class="flex items-center justify-between gap-2 pt-0.5 flex-wrap">
          <span v-if="getRelevancePct(c.relevance_score) !== null" class="text-[11px] font-mono text-text-muted tabular-nums">
            Độ khớp ngữ nghĩa: {{ getRelevancePct(c.relevance_score) }}%
          </span>
          <span v-else class="text-[11px] text-text-muted">Tài liệu giáo trình</span>
          <RouterLink
            :to="courseTarget"
            class="inline-flex items-center gap-1 text-[11px] font-semibold text-primary-text hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          >
            <BookOpen class="w-3 h-3" aria-hidden="true" />
            {{ effectiveCourseId ? 'Mở học phần' : 'Thư viện tài liệu' }}
          </RouterLink>
        </div>
      </div>
    </template>
  </div>
</template>
