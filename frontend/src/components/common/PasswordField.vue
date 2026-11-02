<script setup lang="ts">
import { ref } from 'vue'

import AppIcon from './AppIcon.vue'

defineProps<{
  id: string
  label: string
  placeholder?: string
  autocomplete?: string
  error?: string
}>()

const model = defineModel<string>({ required: true })
const visible = ref(false)
</script>

<template>
  <div>
    <label class="field-label" :for="id">{{ label }}</label>
    <div class="relative">
      <input
        :id="id"
        v-model="model"
        class="field-input pr-12"
        :type="visible ? 'text' : 'password'"
        :placeholder="placeholder"
        :autocomplete="autocomplete"
        :aria-invalid="Boolean(error)"
        required
      />
      <button
        type="button"
        class="btn-icon absolute top-1.5 right-1.5"
        :aria-label="visible ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'"
        :aria-pressed="visible"
        @click="visible = !visible"
      >
        <AppIcon :name="visible ? 'visibility' : 'visibility_off'" />
      </button>
    </div>
    <p v-if="error" class="field-error" role="alert">{{ error }}</p>
  </div>
</template>
