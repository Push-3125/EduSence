<script setup lang="ts">
import { useId } from 'vue';

export interface SelectOption {
  value: string;
  label: string;
}

defineOptions({
  inheritAttrs: false,
});

const model = defineModel<string | number>({ default: '' });

const props = withDefaults(
  defineProps<{
    label?: string;
    error?: string;
    options: SelectOption[];
    id?: string;
    className?: string;
  }>(),
  {
    className: '',
  },
);

const generatedId = useId();
const selectId = props.id ?? generatedId;
</script>

<template>
  <div class="w-full space-y-1.5">
    <label v-if="label" :for="selectId" class="block text-sm font-medium text-[#334155]">
      {{ label }}
    </label>
    <select
      :id="selectId"
      v-model="model"
      :aria-invalid="Boolean(error)"
      :class="`w-full min-h-[42px] rounded-xl bg-white border px-3.5 py-2 text-sm text-[#334155] transition-colors focus:outline-none focus:ring-2 focus:ring-[#7C3AED] focus:border-[#7C3AED] disabled:bg-[#F3F4F6] cursor-pointer ${
        error ? 'border-[#EF4444]' : 'border-[#E5E7EB]'
      } ${className}`"
      v-bind="$attrs"
    >
      <option v-for="opt in options" :key="opt.value" :value="opt.value">
        {{ opt.label }}
      </option>
    </select>
    <p v-if="error" class="text-xs font-medium text-[#EF4444]" role="alert">
      {{ error }}
    </p>
  </div>
</template>
