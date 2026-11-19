<script setup lang="ts">
import { computed } from 'vue';
import { renderAIMarkdownHtml } from '../../lib/renderAIMarkdown';

const props = withDefaults(
  defineProps<{
    content?: string | null;
    isUser?: boolean;
    isStreaming?: boolean;
    className?: string;
  }>(),
  {
    isUser: false,
    isStreaming: false,
    className: '',
  },
);

const renderedHtml = computed(() =>
  renderAIMarkdownHtml(props.content, {
    isUser: props.isUser,
    isStreaming: props.isStreaming,
  }),
);

const handleContainerClick = async (event: MouseEvent) => {
  const target = event.target as HTMLElement | null;
  const copyBtn = target?.closest<HTMLButtonElement>('button[data-copy-code="true"]');
  if (!copyBtn) return;

  const wrapper = copyBtn.closest('div.my-3');
  const codeText = wrapper?.querySelector('pre > code')?.textContent ?? '';
  if (!codeText) return;

  try {
    await navigator.clipboard.writeText(codeText);
    copyBtn.textContent = 'Đã sao chép';
    copyBtn.classList.add('text-emerald-400');
    setTimeout(() => {
      copyBtn.textContent = 'Sao chép';
      copyBtn.classList.remove('text-emerald-400');
    }, 2000);
  } catch {
    // Fallback if clipboard API is unavailable
  }
};
</script>

<template>
  <!-- eslint-disable-next-line vue/no-v-html -->
  <div
    v-if="renderedHtml"
    :class="
      isUser
        ? `space-y-1.5 text-sm leading-relaxed text-white ${className}`
        : `ai-markdown-content text-sm leading-relaxed text-slate-900 dark:text-slate-100 font-medium max-w-full space-y-2 overflow-hidden ${className}`
    "
    @click="handleContainerClick"
    v-html="renderedHtml"
  />
</template>
