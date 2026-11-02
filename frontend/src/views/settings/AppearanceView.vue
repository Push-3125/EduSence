<script setup lang="ts">
import { onBeforeUnmount, reactive, watch } from 'vue'

import AppIcon from '@/components/common/AppIcon.vue'
import { useToast } from '@/composables/useToast'
import { DEFAULT_APPEARANCE, useAppearanceStore, type AppearanceSettings } from '@/stores/appearance'

const THEMES = [
  { value: 'light', icon: 'light_mode', title: 'Giao diện sáng (Light Mode)', text: 'Nền trắng sáng, tối ưu cho học tập ban ngày.' },
  { value: 'dark', icon: 'dark_mode', title: 'Giao diện tối (Dark Mode)', text: 'Tông xám than dịu mắt khi ôn bài ban đêm.' },
  { value: 'system', icon: 'brightness_auto', title: 'Tự động theo hệ thống', text: 'Chuyển đổi theo thiết lập của hệ điều hành.' },
] as const
const ACCENTS = [
  { value: 'violet', label: 'Tím EduSense', swatch: 'bg-swatch-violet' },
  { value: 'sapphire', label: 'Xanh Sapphire', swatch: 'bg-swatch-sapphire' },
  { value: 'emerald', label: 'Xanh Ngọc Emerald', swatch: 'bg-swatch-emerald' },
  { value: 'sunset', label: 'Cam Nắng Sunset', swatch: 'bg-swatch-sunset' },
  { value: 'rose', label: 'Hồng Rose', swatch: 'bg-swatch-rose' },
] as const
const SCALES = [
  { value: 1, label: 'Tiêu chuẩn (100%)' },
  { value: 1.15, label: 'Lớn hơn (115%)' },
  { value: 1.3, label: 'Rất lớn (130%)' },
] as const
const FONTS = [
  { value: 'Be Vietnam Pro', hint: 'Chuẩn dấu tiếng Việt (Mặc định)' },
  { value: 'Inter', hint: 'Hình học hiện đại, tinh gọn' },
  { value: 'Roboto Mono', hint: 'Đơn cách, đọc source code' },
] as const
const TOGGLES = [
  { key: 'reducedMotion', icon: 'motion_photos_off', title: 'Giảm chuyển động', text: 'Tắt các hiệu ứng hoạt ảnh và chuyển cảnh.' },
  { key: 'warmTint', icon: 'wb_twilight', title: 'Bộ lọc ánh sáng vàng', text: 'Thêm lớp lọc màu ấm nhẹ để dịu mắt khi học khuya.' },
  { key: 'highContrast', icon: 'contrast', title: 'Tương phản cao', text: 'Tăng độ đậm của chữ và đường viền.' },
] as const

const toast = useToast()
const store = useAppearanceStore()
const draft = reactive<AppearanceSettings>({ ...store.saved })

watch(draft, (value) => store.preview({ ...value }))

function save(): void {
  store.save({ ...draft })
  toast.success('Đã lưu cài đặt giao diện trên trình duyệt này.')
}

function resetDefaults(): void {
  Object.assign(draft, DEFAULT_APPEARANCE)
}

// Unsaved previews must not outlive this page.
onBeforeUnmount(store.init)
</script>

<template>
  <section class="card mb-6 flex flex-wrap items-center justify-between gap-4 !p-8">
    <div class="max-w-2xl">
      <p class="mb-1 text-xs font-semibold tracking-wide text-ink-2 uppercase">Cài đặt tài khoản › <span class="text-primary">Cài đặt giao diện</span></p>
      <h1 class="text-3xl font-bold">Cài đặt giao diện</h1>
      <p class="mt-1 text-ink-2">Tùy chỉnh chủ đề, cỡ chữ và màu chủ đạo trên trình duyệt này.</p>
    </div>
    <div class="flex gap-3">
      <button type="button" class="btn btn-muted" @click="resetDefaults"><AppIcon name="refresh" :size="18" />Mặc định</button>
      <button type="button" class="btn btn-primary" @click="save"><AppIcon name="check" :size="18" />Lưu</button>
    </div>
  </section>

  <h2 class="mb-3 border-l-4 border-primary pl-2 text-xl font-semibold">1. Chế độ hiển thị</h2>
  <div class="mb-6 grid gap-4 md:grid-cols-3" role="radiogroup" aria-label="Chế độ hiển thị">
    <button
      v-for="theme in THEMES"
      :key="theme.value"
      type="button"
      role="radio"
      class="card cursor-pointer text-left ring-2"
      :class="draft.theme === theme.value ? 'ring-primary' : 'ring-transparent'"
      :aria-checked="draft.theme === theme.value"
      @click="draft.theme = theme.value"
    >
      <span class="flex size-10 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon :name="theme.icon" /></span>
      <span class="mt-4 block font-semibold">{{ theme.title }}</span>
      <span class="mt-1 block text-sm text-ink-2">{{ theme.text }}</span>
    </button>
  </div>

  <h2 class="mb-3 border-l-4 border-primary pl-2 text-xl font-semibold">2. Màu sắc chủ đạo</h2>
  <section class="card mb-6">
    <div class="grid grid-cols-2 gap-3 md:grid-cols-5" role="radiogroup" aria-label="Màu sắc chủ đạo">
      <button
        v-for="accent in ACCENTS"
        :key="accent.value"
        type="button"
        role="radio"
        class="cursor-pointer rounded-field bg-muted p-4 text-center ring-2"
        :class="draft.accent === accent.value ? 'ring-primary' : 'ring-transparent'"
        :aria-checked="draft.accent === accent.value"
        @click="draft.accent = accent.value"
      >
        <span class="mx-auto flex size-12 items-center justify-center rounded-full text-card" :class="accent.swatch">
          <AppIcon v-if="draft.accent === accent.value" name="check" />
        </span>
        <span class="mt-3 block text-sm font-medium">{{ accent.label }}</span>
      </button>
    </div>
  </section>

  <h2 class="mb-3 border-l-4 border-primary pl-2 text-xl font-semibold">3. Cỡ chữ & khả năng đọc</h2>
  <section class="card mb-6 space-y-6">
    <div>
      <h3 class="mb-3 font-semibold">Cỡ chữ hiển thị</h3>
      <div class="grid gap-3 sm:grid-cols-3" role="radiogroup" aria-label="Cỡ chữ">
        <button v-for="scale in SCALES" :key="scale.value" type="button" role="radio" class="cursor-pointer rounded-field bg-muted p-3 text-sm ring-2" :class="draft.fontScale === scale.value ? 'ring-primary' : 'ring-transparent'" :aria-checked="draft.fontScale === scale.value" @click="draft.fontScale = scale.value">{{ scale.label }}</button>
      </div>
    </div>
    <div>
      <h3 class="mb-3 font-semibold">Phông chữ</h3>
      <div class="grid gap-3 sm:grid-cols-3" role="radiogroup" aria-label="Phông chữ">
        <button v-for="font in FONTS" :key="font.value" type="button" role="radio" class="cursor-pointer rounded-field bg-muted p-3 text-left text-sm ring-2" :class="draft.font === font.value ? 'ring-primary' : 'ring-transparent'" :aria-checked="draft.font === font.value" @click="draft.font = font.value">
          <span class="block font-semibold" :style="{ fontFamily: font.value }">{{ font.value }}</span>
          <span class="text-xs text-ink-2">{{ font.hint }}</span>
        </button>
      </div>
    </div>
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h3 class="font-semibold">Độ giãn dòng</h3>
      <div class="segmented" role="group" aria-label="Độ giãn dòng">
        <button type="button" :aria-pressed="draft.lineHeight === 'relaxed'" @click="draft.lineHeight = 'relaxed'">Thoáng đãng</button>
        <button type="button" :aria-pressed="draft.lineHeight === 'normal'" @click="draft.lineHeight = 'normal'">Tiêu chuẩn</button>
      </div>
    </div>
  </section>

  <h2 class="mb-3 border-l-4 border-primary pl-2 text-xl font-semibold">4. Hỗ trợ tập trung & chống mỏi mắt</h2>
  <section class="card">
    <ul>
      <li v-for="toggle in TOGGLES" :key="toggle.key" class="flex items-center gap-4 border-b border-line py-4 first:pt-0 last:border-0 last:pb-0">
        <span class="flex size-10 items-center justify-center rounded-full bg-primary-soft text-primary"><AppIcon :name="toggle.icon" /></span>
        <div class="min-w-0 flex-1">
          <p class="font-semibold">{{ toggle.title }}</p>
          <p class="text-sm text-ink-2">{{ toggle.text }}</p>
        </div>
        <label class="relative inline-flex cursor-pointer">
          <span class="sr-only">{{ toggle.title }}</span>
          <input v-model="draft[toggle.key]" type="checkbox" class="peer sr-only" />
          <span class="h-6 w-11 rounded-full bg-muted-strong transition-colors peer-checked:bg-primary peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-primary" />
          <span class="absolute top-0.5 left-0.5 size-5 rounded-full bg-card shadow transition-transform peer-checked:translate-x-5" />
        </label>
      </li>
    </ul>
  </section>
</template>
