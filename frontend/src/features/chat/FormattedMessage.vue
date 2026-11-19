<script setup lang="ts">
import AIMarkdown from '../../components/ui/AIMarkdown.vue';

withDefaults(
  defineProps<{
    content: string;
    isUser?: boolean;
    className?: string;
  }>(),
  {
    isUser: false,
    className: '',
  },
);
</script>

<template>
  <AIMarkdown :content="content" :is-user="isUser" :class-name="className" />
</template>
