<script setup lang="ts">
import { computed } from 'vue';
import { BookOpen } from 'lucide-vue-next';

const props = withDefaults(
  defineProps<{
    courseCode?: string | null;
    courseName: string;
    status?: 'active' | 'archived' | string;
    semester?: string | null;
    academicYear?: string | null;
    index?: number;
  }>(),
  {
    status: 'active',
    index: 0,
  },
);

const COVER_PALETTES = [
  { bg: 'from-[#6D28D9] via-[#7C3AED] to-[#5B21B6]' },
  { bg: 'from-[#5B21B6] via-[#6D28D9] to-[#7C3AED]' },
  { bg: 'from-[#4C1D95] via-[#6D28D9] to-[#7C3AED]' },
];

const palette = computed(() => COVER_PALETTES[props.index % COVER_PALETTES.length]);
const isArchived = computed(() => props.status === 'archived');
</script>

<template>
  <div
    :class="`relative h-28 w-full rounded-2xl overflow-hidden p-4 flex flex-col justify-between ${
      isArchived
        ? 'bg-gradient-to-br from-slate-600 via-slate-700 to-slate-800 text-white'
        : `bg-gradient-to-br ${palette.bg} text-white`
    }`"
  >
    <!-- Bespoke Isometric 3D-inspired Vector Motif -->
    <svg
      class="absolute right-0 bottom-0 w-36 h-28 opacity-25 pointer-events-none"
      viewBox="0 0 160 120"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <rect
        x="74"
        y="18"
        width="68"
        height="46"
        rx="10"
        transform="rotate(-8 74 18)"
        fill="white"
        fill-opacity="0.35"
      />
      <rect
        x="52"
        y="42"
        width="76"
        height="52"
        rx="12"
        transform="rotate(6 52 42)"
        fill="white"
        fill-opacity="0.55"
      />
      <circle cx="126" cy="34" r="14" fill="#EDE9FE" fill-opacity="0.6" />
      <path
        d="M64 62 H108 M64 74 H94"
        stroke="#6D28D9"
        stroke-width="3"
        stroke-linecap="round"
      />
    </svg>

    <!-- Top Row: Course Code Pill & Status -->
    <div class="relative z-10 flex items-center justify-between gap-2">
      <span class="px-2.5 py-1 rounded-lg bg-white/20 backdrop-blur-xs border border-white/25 text-xs font-mono font-extrabold tracking-wider text-white">
        {{ courseCode || 'CHUNG' }}
      </span>

      <span
        :class="`px-2.5 py-0.5 rounded-lg text-[11px] font-bold border ${
          isArchived
            ? 'bg-white/15 border-white/20 text-slate-100'
            : 'bg-emerald-400/20 border-emerald-300/40 text-emerald-100'
        }`"
      >
        {{ isArchived ? 'Đã lưu trữ' : 'Đang học' }}
      </span>
    </div>

    <!-- Bottom Row: Semester & Online Tag -->
    <div class="relative z-10 flex items-center justify-between text-[11px] font-mono text-[#EDE9FE]/90">
      <span>{{ semester || 'HK1' }} • {{ academicYear || '2026-2027' }}</span>
      <span class="inline-flex items-center gap-1 font-semibold">
        <BookOpen class="w-3.5 h-3.5" />
        <span>Trực tuyến</span>
      </span>
    </div>
  </div>
</template>
