<script setup lang="ts">
import { useId } from 'vue';

defineOptions({
  inheritAttrs: false,
});

const model = defineModel<string | number>({ default: '' });

const props = withDefaults(
  defineProps<{
    label?: string;
    error?: string;
    helperText?: string;
    id?: string;
    className?: string;
  }>(),
  {
    className: '',
  },
);

const generatedId = useId();
const inputId = props.id ?? generatedId;
</script>

<template>
  <div class="w-full space-y-1.5">
    <label v-if="label" :for="inputId" class="block text-sm font-medium text-[#334155]">
      {{ label }}
    </label>
    <div class="relative">
      <span
        v-if="$slots.leftIcon"
        class="absolute inset-y-0 left-0 pl-3.5 flex items-center text-[#64748B] pointer-events-none [&>svg]:w-4.5 [&>svg]:h-4.5 [&>svg]:stroke-[2.2]"
      >
        <slot name="leftIcon" />
      </span>
      <input
        :id="inputId"
        v-model="model"
        :aria-invalid="Boolean(error)"
        :aria-describedby="error ? `${inputId}-error` : undefined"
        :class="`w-full min-h-[42px] rounded-xl bg-white border px-3.5 py-2 text-sm text-[#334155] placeholder:text-[#94A3B8] transition-colors focus:outline-none focus:ring-2 focus:ring-[#7C3AED] focus:border-[#7C3AED] disabled:bg-[#F3F4F6] disabled:cursor-not-allowed ${
          $slots.leftIcon ? 'pl-10' : ''
        } ${error ? 'border-[#EF4444]' : 'border-[#E5E7EB]'} ${className}`"
        v-bind="$attrs"
      />
    </div>
    <p v-if="error" :id="`${inputId}-error`" class="text-xs font-medium text-[#EF4444]" role="alert">
      {{ error }}
    </p>
    <p v-else-if="helperText" class="text-xs text-[#94A3B8]">
      {{ helperText }}
    </p>
  </div>
</template>
