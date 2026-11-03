<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, watch } from 'vue'

import AppIcon from '@/components/common/AppIcon.vue'
import SectionTitle from '@/components/common/SectionTitle.vue'
import SettingsHeader from '@/components/common/SettingsHeader.vue'
import ToggleSwitch from '@/components/common/ToggleSwitch.vue'
import { useToast } from '@/composables/useToast'
import { DEFAULT_APPEARANCE, useAppearanceStore, type AppearanceSettings } from '@/stores/appearance'

const THEMES = [
  { value: 'light', icon: 'light_mode', title: 'Giao diện sáng (Light Mode)', text: 'Nền trắng sáng, độ tương phản tiêu chuẩn tối ưu cho học tập ban ngày.', footer: 'Độ chói tiêu chuẩn' },
  { value: 'dark', icon: 'dark_mode', title: 'Giao diện tối (Dark Mode)', text: 'Tông xám than & đen dịu mắt khi ôn bài ban đêm.', footer: 'Dịu mắt ban đêm' },
  { value: 'system', icon: 'brightness_auto', title: 'Tự động theo hệ thống', text: 'Tự động chuyển đổi sáng hoặc tối đồng bộ theo thiết lập hệ điều hành.', footer: 'Mặc định hệ thống' },
] as const
const ACCENTS = [
  { value: 'violet', label: 'Tím EduSense', hint: 'Mặc định', swatch: 'bg-swatch-violet' },
  { value: 'sapphire', label: 'Xanh Sapphire', hint: 'Năng động', swatch: 'bg-swatch-sapphire' },
  { value: 'emerald', label: 'Xanh Ngọc Emerald', hint: 'Thư thái', swatch: 'bg-swatch-emerald' },
  { value: 'sunset', label: 'Cam Nắng Sunset', hint: 'Sáng tạo', swatch: 'bg-swatch-sunset' },
  { value: 'rose', label: 'Hồng Rose', hint: 'Nổi bật', swatch: 'bg-swatch-rose' },
] as const
const SCALES = [
  { value: 1, label: 'Tiêu chuẩn (100%)', sample: 'text-base' },
  { value: 1.15, label: 'Lớn hơn (115%)', sample: 'text-lg' },
  { value: 1.3, label: 'Rất lớn (130%)', sample: 'text-xl' },
] as const
const FONTS = [
  { value: 'Be Vietnam Pro', hint: 'Chuẩn dấu tiếng Việt (Mặc định)' },
  { value: 'Inter', hint: 'Hình học hiện đại, tinh gọn' },
  { value: 'Roboto Mono', hint: 'Đơn cách, đọc source code CNTT' },
] as const
const TOGGLES = [
  { key: 'zenFocus', icon: 'self_improvement', title: 'Chế độ tập trung (Zen Focus)', sub: 'Tự động ẩn thanh bên khi làm bài luyện tập', text: 'Thu gọn thanh điều hướng và mở rộng khung làm bài trắc nghiệm trực tuyến.' },
  { key: 'reducedMotion', icon: 'motion_photos_off', title: 'Giảm chuyển động (Reduced Motion)', sub: 'Hạn chế tối đa hiệu ứng chuyển cảnh mượt', text: 'Tắt các hiệu ứng hoạt ảnh và chuyển tab. Phù hợp cho thiết bị cấu hình thấp hoặc giảm mệt mỏi tiền đình.' },
  { key: 'warmTint', icon: 'wb_twilight', title: 'Bộ lọc ánh sáng vàng (Eye Care / Warm Tint)', sub: 'Bảo vệ mắt khi làm đồ án thâu đêm', text: 'Thêm lớp lọc màu ấm nhẹ để dịu mắt khi học khuya.' },
  { key: 'highContrast', icon: 'contrast', title: 'Tương phản cao (High Contrast)', sub: 'Tăng độ nét đường viền và ký hiệu', text: 'Tăng cường độ đậm của chữ, đường viền và biểu đồ kết quả học tập.' },
] as const

const toast = useToast()
const store = useAppearanceStore()
const draft = reactive<AppearanceSettings>({ ...store.saved })

const activeTheme = computed(() => THEMES.find((theme) => theme.value === draft.theme)?.title ?? '')
const activeToggles = computed(() => TOGGLES.filter((toggle) => draft[toggle.key]).length)
const scalePercent = computed(() => Math.round(draft.fontScale * 100))

watch(draft, (value) => store.preview({ ...value }))

function save(): void {
  store.save({ ...draft })
  toast.success('Đã lưu cài đặt giao diện trên trình duyệt này.')
}

function resetDefaults(): void {
  Object.assign(draft, DEFAULT_APPEARANCE)
}

onBeforeUnmount(store.init)
</script>

<template>
  <SettingsHeader
    crumb="Cài đặt giao diện"
    title="Cài đặt giao diện"
    description="Tùy chỉnh chủ đề hiển thị, cỡ chữ, màu sắc chủ đạo và chế độ đọc tối ưu trải nghiệm học tập trên trình duyệt này."
  >
    <template #meta><span class="chip mt-1.5">Đang áp dụng: {{ activeTheme }}</span></template>
    <button type="button" class="btn btn-muted btn-sm" @click="resetDefaults"><AppIcon name="refresh" :size="16" />Mặc định</button>
    <button type="button" class="btn btn-primary btn-sm" @click="save"><AppIcon name="check" :size="16" />Lưu</button>
  </SettingsHeader>

  <SectionTitle title="1. Chế độ hiển thị (Theme mode)" note="Tự thích ứng theo thiết bị" />
  <div class="grid gap-4 md:grid-cols-3" role="radiogroup" aria-label="Chế độ hiển thị">
    <button
      v-for="theme in THEMES"
      :key="theme.value"
      type="button"
      role="radio"
      class="card flex cursor-pointer flex-col text-left ring-2 transition-colors"
      :class="draft.theme === theme.value ? 'border-primary ring-primary/30' : 'ring-transparent'"
      :aria-checked="draft.theme === theme.value"
      @click="draft.theme = theme.value"
    >
      <span class="flex items-center justify-between">
        <span class="flex size-10 items-center justify-center rounded-2xl bg-primary-soft text-primary">
          <AppIcon :name="theme.icon" :size="20" />
        </span>
        <span
          class="flex size-6 items-center justify-center rounded-full border-2"
          :class="draft.theme === theme.value ? 'border-primary bg-primary text-on-primary' : 'border-line'"
        >
          <AppIcon v-if="draft.theme === theme.value" name="check" :size="14" />
        </span>
      </span>
      <span class="mt-3 grid h-20 overflow-hidden rounded-2xl border-2 border-line" :class="theme.value === 'system' ? 'grid-cols-2' : ''" aria-hidden="true">
        <span v-if="theme.value !== 'dark'" class="block space-y-2 bg-preview-light p-3">
          <span class="block h-1.5 w-1/3 rounded-full bg-primary" />
          <span class="block h-1.5 w-2/3 rounded-full bg-preview-light-line" />
          <span class="block h-1.5 w-1/2 rounded-full bg-preview-light-line" />
        </span>
        <span v-if="theme.value !== 'light'" class="block space-y-2 bg-preview-dark p-3">
          <span class="block h-1.5 w-1/3 rounded-full bg-primary" />
          <span class="block h-1.5 w-2/3 rounded-full bg-preview-dark-line" />
          <span class="block h-1.5 w-1/2 rounded-full bg-preview-dark-line" />
        </span>
      </span>
      <span class="mt-3 flex items-start justify-between gap-2 text-sm font-extrabold text-ink">
        {{ theme.title }}
        <span v-if="draft.theme === theme.value" class="chip bg-primary text-on-primary">Đang chọn</span>
      </span>
      <span class="mt-1 flex-1 text-xs font-medium text-ink-2">{{ theme.text }}</span>
      <span class="mt-2.5 text-xs font-bold text-ink-2">{{ theme.footer }}</span>
    </button>
  </div>

  <SectionTitle title="2. Màu sắc chủ đạo (Accent Color)" note="Áp dụng nút bấm, biểu tượng và thanh tiến độ" />
  <section class="card">
    <p class="mb-4 text-xs text-ink-2">
      Lựa chọn tông màu nhấn thương hiệu đồng hành trong toàn bộ giáo trình, thông báo và trợ lý AI EduSense.
    </p>
    <div class="grid grid-cols-2 gap-3 md:grid-cols-5" role="radiogroup" aria-label="Màu sắc chủ đạo">
      <button
        v-for="accent in ACCENTS"
        :key="accent.value"
        type="button"
        role="radio"
        class="cursor-pointer rounded-field border border-line bg-muted/50 p-3.5 text-center ring-2"
        :class="draft.accent === accent.value ? 'ring-primary' : 'ring-transparent'"
        :aria-checked="draft.accent === accent.value"
        @click="draft.accent = accent.value"
      >
        <span class="mx-auto flex size-10 items-center justify-center rounded-full text-card" :class="accent.swatch">
          <AppIcon v-if="draft.accent === accent.value" name="check" />
        </span>
        <span class="mt-2.5 block text-xs font-semibold">{{ accent.label }}</span>
        <span class="text-xs text-ink-2">{{ accent.hint }}</span>
      </button>
    </div>
  </section>

  <SectionTitle title="3. Cỡ chữ & Khả năng đọc (Typography & Readability)" />
  <section class="card space-y-5">
    <div>
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h3 class="flex items-center gap-2 text-base font-semibold">
          <AppIcon name="format_size" class="text-primary" />Cỡ chữ hiển thị
        </h3>
        <span class="chip tabular-nums">{{ scalePercent }}%</span>
      </div>
      <p class="mt-1 mb-3 text-xs text-ink-2">
        Điều chỉnh kích thước phông chữ toàn ứng dụng phù hợp với cự ly màn hình máy tính.
      </p>
      <div class="grid gap-3 sm:grid-cols-3" role="radiogroup" aria-label="Cỡ chữ">
        <button
          v-for="scale in SCALES"
          :key="scale.value"
          type="button"
          role="radio"
          class="cursor-pointer rounded-field border border-line bg-muted/50 p-3 text-center text-xs ring-2"
          :class="draft.fontScale === scale.value ? 'bg-primary-soft text-primary-strong ring-primary' : 'ring-transparent'"
          :aria-checked="draft.fontScale === scale.value"
          @click="draft.fontScale = scale.value"
        >
          <span class="block font-semibold" :class="scale.sample">A</span>
          {{ scale.label }}
        </button>
      </div>
    </div>
    <div>
      <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 class="flex items-center gap-2 text-base font-semibold">
          <AppIcon name="font_download" class="text-primary" />Phông chữ học thuật
        </h3>
        <span class="text-xs text-ink-2">Tối ưu hiển thị tiếng Việt & code</span>
      </div>
      <div class="grid gap-3 sm:grid-cols-3" role="radiogroup" aria-label="Phông chữ">
        <button
          v-for="font in FONTS"
          :key="font.value"
          type="button"
          role="radio"
          class="cursor-pointer rounded-field border border-line bg-muted/50 p-3 text-left text-xs ring-2"
          :class="draft.font === font.value ? 'ring-primary' : 'ring-transparent'"
          :aria-checked="draft.font === font.value"
          @click="draft.font = font.value"
        >
          <span class="block text-sm font-semibold" :class="draft.font === font.value ? 'text-primary' : ''" :style="{ fontFamily: font.value }">
            {{ font.value }}
          </span>
          <span class="text-xs text-ink-2">{{ font.hint }}</span>
        </button>
      </div>
    </div>
    <div class="flex flex-wrap items-center gap-3">
      <span class="flex size-9 items-center justify-center rounded-field bg-primary-soft text-primary">
        <AppIcon name="format_line_spacing" />
      </span>
      <div class="min-w-0 flex-1 basis-56">
        <h3 class="text-base font-semibold">Độ giãn dòng (Line height)</h3>
        <p class="text-xs text-ink-2">Khoảng cách thoáng giữa các đoạn văn giáo trình và câu trả lời AI.</p>
      </div>
      <div class="segmented" role="group" aria-label="Độ giãn dòng">
        <button type="button" :aria-pressed="draft.lineHeight === 'relaxed'" @click="draft.lineHeight = 'relaxed'">
          Thoáng đãng
        </button>
        <button type="button" :aria-pressed="draft.lineHeight === 'normal'" @click="draft.lineHeight = 'normal'">
          Tiêu chuẩn
        </button>
      </div>
    </div>
  </section>

  <SectionTitle title="4. Chế độ hỗ trợ tập trung & Chống mỏi mắt" :note="`${activeToggles}/${TOGGLES.length} chế độ đang bật`" />
  <section class="card">
    <ul class="divide-y divide-line">
      <li v-for="toggle in TOGGLES" :key="toggle.key" class="py-4 first:pt-0 last:pb-0">
        <div class="flex items-center gap-3">
          <span class="flex size-9 shrink-0 items-center justify-center rounded-field bg-primary-soft text-primary">
            <AppIcon :name="toggle.icon" />
          </span>
          <div class="min-w-0 flex-1">
            <p class="text-sm font-semibold">{{ toggle.title }}</p>
            <p class="text-xs text-ink-2">{{ toggle.sub }}</p>
          </div>
          <ToggleSwitch v-model="draft[toggle.key]" :label="toggle.title" />
        </div>
        <p class="mt-1.5 text-xs text-ink-2">{{ toggle.text }}</p>
      </li>
    </ul>
  </section>

  <SectionTitle title="5. Bản xem trước giao diện thực tế" note="Cập nhật trực tiếp" />
  <section class="card">
    <div class="mb-3 flex items-center justify-between gap-2 text-xs text-ink-2">
      Mô phỏng bài học & gợi ý AI
      <span class="chip chip-muted tabular-nums">Cỡ chữ {{ scalePercent }}%</span>
    </div>
    <div class="rounded-field border border-line bg-muted/50 p-4">
      <div class="flex items-center gap-2 border-b border-line pb-2.5">
        <span class="flex size-7 items-center justify-center rounded-full bg-primary text-on-primary">
          <AppIcon name="auto_awesome" :size="15" fill />
        </span>
        <span class="text-xs font-semibold">EduSense AI</span>
        <span class="ml-auto size-2 rounded-full bg-primary" />
      </div>
      <div class="mt-3 rounded-field border border-line bg-card p-3">
        <span class="chip">Ví dụ minh họa</span>
        <h3 class="mt-2 text-base font-semibold">Chuẩn hóa cơ sở dữ liệu 3NF & BCNF</h3>
        <p class="mt-1 text-xs text-ink-2">
          Một lược đồ quan hệ R ở dạng chuẩn 3NF nếu với mọi phụ thuộc hàm X → A, hoặc X là siêu khóa hoặc A là thuộc tính khóa nguyên tố.
        </p>
      </div>
      <div class="mt-3 flex flex-wrap items-center justify-between gap-2">
        <span class="flex items-center gap-1 text-xs text-primary"><AppIcon name="timer" :size="15" />Ước tính đọc: 8 phút</span>
        <span class="btn btn-primary btn-sm">Bắt đầu ôn thi <AppIcon name="arrow_forward" :size="14" /></span>
      </div>
    </div>
    <p class="mt-3 flex items-center gap-2 rounded-field bg-muted p-3 text-xs text-ink-2">
      <AppIcon name="info" :size="16" class="text-primary" />Các thay đổi chỉ áp dụng trên trình duyệt này sau khi bấm Lưu.
    </p>
  </section>
</template>
