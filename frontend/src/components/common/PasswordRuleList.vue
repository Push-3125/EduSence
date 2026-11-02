<script setup lang="ts">
import { computed } from 'vue'

import { passwordRules } from '@/utils/password'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ password: string }>()

const rules = computed(() => passwordRules(props.password))
</script>

<template>
  <ul class="grid gap-1 text-xs sm:grid-cols-2">
    <li v-for="rule in rules" :key="rule.label" class="flex items-center gap-1" :class="rule.passed ? 'text-success' : 'text-ink-2'">
      <AppIcon :name="rule.passed ? 'check_circle' : 'radio_button_unchecked'" :size="14" />
      {{ rule.label }}
    </li>
  </ul>
</template>
