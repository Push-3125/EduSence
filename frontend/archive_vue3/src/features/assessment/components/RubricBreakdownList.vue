<script setup lang="ts">
import { computed } from 'vue'

import type { Schemas } from '@/api/schema'
import AppIcon from '@/components/common/AppIcon.vue'

const props = defineProps<{
  breakdown?: (Record<string, unknown> | Schemas['RubricCriterionGrade'])[] | null
}>()

interface NormalizedCriterion {
  criterion_name: string
  awarded_points: number
  max_points: number
  comment: string
}

function isRubricObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

const criteria = computed<NormalizedCriterion[]>(() => {
  if (!Array.isArray(props.breakdown)) return []
  return props.breakdown
    .filter(isRubricObject)
    .map((item) => ({
      criterion_name: typeof item.criterion_name === 'string' ? item.criterion_name : 'Tiêu chí đánh giá',
      awarded_points: typeof item.awarded_points === 'number' ? item.awarded_points : 0,
      max_points: typeof item.max_points === 'number' ? item.max_points : 0,
      comment: typeof item.comment === 'string' ? item.comment : '',
    }))
})
</script>

<template>
  <div v-if="criteria.length" class="mt-3 rounded-2xl border-2 border-line bg-muted/40 p-3.5">
    <p class="mb-2 flex items-center gap-1.5 text-xs font-extrabold tracking-wider text-ink-2 uppercase">
      <AppIcon name="fact_check" :size="15" class="text-primary" />
      Chi tiết chấm theo tiêu chí (Rubric)
    </p>
    <ul class="divide-y divide-line text-xs">
      <li v-for="(item, index) in criteria" :key="index" class="py-2.5 first:pt-0 last:pb-0">
        <div class="flex items-center justify-between gap-2 font-extrabold text-ink">
          <span>{{ item.criterion_name }}</span>
          <span class="chip tabular-nums" :class="item.awarded_points === item.max_points ? 'chip-success' : 'chip-muted'">
            {{ item.awarded_points }}/{{ item.max_points }} điểm
          </span>
        </div>
        <p v-if="item.comment" class="mt-1 font-medium text-ink-2">{{ item.comment }}</p>
      </li>
    </ul>
  </div>
</template>
