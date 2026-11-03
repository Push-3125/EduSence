<script setup lang="ts">
import { computed, onMounted } from 'vue'

import { apiRequest } from '@/api/client'
import AppIcon from '@/components/common/AppIcon.vue'
import AsyncState from '@/components/common/AsyncState.vue'
import ProgressBar from '@/components/common/ProgressBar.vue'
import { useAsync } from '@/composables/useAsync'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { groupAssignments } from '@/utils/assignments'
import {
  addDays,
  dayLabel,
  daysUntil,
  formatDate,
  formatDateTime,
  formatRelative,
  formatTime,
  shortDayLabel,
  startOfWeek,
  toIsoDate,
} from '@/utils/format'
import { fileKind } from '@/utils/labels'

const auth = useAuthStore()
const toast = useToast()

const { data, loading, error, run } = useAsync(async () => {
  const weekStart = startOfWeek(new Date())
  const [progress, assignments, calendar, documents, subscription, courses] = await Promise.all([
    apiRequest('/api/v1/progress/dashboard', 'get'),
    apiRequest('/api/v1/assignments', 'get', { query: { limit: 100 } }),
    apiRequest('/api/v1/calendar', 'get', {
      query: { from_date: toIsoDate(weekStart), to_date: toIsoDate(addDays(weekStart, 6)) },
    }),
    apiRequest('/api/v1/documents', 'get', {
      query: { limit: 3, sort_by: 'updated_at', sort_order: 'desc' },
    }),
    apiRequest('/api/v1/subscriptions/current', 'get'),
    apiRequest('/api/v1/courses', 'get', { query: { limit: 100 } }),
  ])
  return {
    progress: progress.data,
    assignments: assignments.data.items,
    weekEvents: calendar.data.events,
    documents: documents.data.items,
    subscription: subscription.data,
    courses: courses.data.items,
    weekStart,
  }
})

const firstName = computed(() => auth.user?.full_name.trim().split(/\s+/).pop() ?? 'Bạn')
const greetingByHour = computed(() => {
  const h = new Date().getHours()
  if (h < 12) return 'Chào buổi sáng'
  if (h < 18) return 'Chào buổi chiều'
  return 'Chào buổi tối'
})

const today = new Date()
const todayEvents = computed(() =>
  (data.value?.weekEvents ?? [])
    .filter((event) => daysUntil(event.start_time) === 0)
    .sort((a, b) => new Date(a.start_time).getTime() - new Date(b.start_time).getTime()),
)

const nextDeadlines = computed(() => {
  const groups = groupAssignments(data.value?.assignments ?? [])
  return [...groups.overdue, ...groups.thisWeek, ...groups.upcoming].slice(0, 4)
})

const atRiskCourses = computed(() =>
  (data.value?.progress.courses ?? []).filter((course) => course.risk_status !== 'on_track'),
)

const overallPercent = computed(() =>
  Math.min(100, Math.max(0, Math.round(data.value?.progress.overall_progress_percent ?? 0))),
)

// SVG Ring circumference for radius=42 (2 * pi * 42 = 263.89)
const RING_CIRCUMFERENCE = 263.89
const ringDashOffset = computed(
  () => RING_CIRCUMFERENCE - (overallPercent.value / 100) * RING_CIRCUMFERENCE,
)

const totalAssignmentsStats = computed(() => {
  const courses = data.value?.progress.courses ?? []
  const completed = courses.reduce((sum, c) => sum + c.assignments_completed, 0)
  const total = courses.reduce((sum, c) => sum + c.assignments_total, 0)
  return { completed, total }
})

const heroText = computed(() => {
  const titles = todayEvents.value.slice(0, 2).map((event) => event.title)
  if (titles.length) return `Lịch trình hôm nay: ${titles.join(' • ')}`
  return 'Hôm nay lịch khá thoáng! Hãy đọc tiếp giáo trình hoặc luyện một bộ câu hỏi ngắn cùng trợ lý AI nhé.'
})

const weekBars = computed(() => {
  const start = data.value?.weekStart ?? startOfWeek(today)
  const counts = Array.from({ length: 7 }, (_, index) => {
    const day = addDays(start, index)
    const count = (data.value?.weekEvents ?? []).filter(
      (event) => toIsoDate(new Date(event.start_time)) === toIsoDate(day),
    ).length
    return { day, count, isToday: toIsoDate(day) === toIsoDate(today) }
  })
  const max = Math.max(1, ...counts.map((item) => item.count))
  return counts.map((item) => ({
    ...item,
    height: item.count ? Math.max(32, (item.count / max) * 100) : 20,
  }))
})

const weekTotal = computed(() => weekBars.value.reduce((total, bar) => total + bar.count, 0))
const isPro = computed(
  () => data.value?.subscription.plan_code === 'pro' && data.value.subscription.is_active,
)

// Friendly subject palette rotation for courses & study cards
const SUBJECT_TONES = [
  { bg: 'bg-primary-soft', text: 'text-primary-strong', badge: 'bg-primary text-on-primary' },
  { bg: 'bg-success-soft', text: 'text-success', badge: 'bg-success text-card' },
  { bg: 'bg-warning-soft', text: 'text-warning', badge: 'bg-warning text-card' },
]

function subjectTone(index: number) {
  return SUBJECT_TONES[index % SUBJECT_TONES.length]!
}

function courseLabel(id: string): string {
  return data.value?.courses.find((course) => course.id === id)?.name ?? 'Môn học chung'
}

function deadlineChip(dueAt?: string | null): { label: string; toneClass: string; icon: string } {
  if (!dueAt) return { label: 'Linh hoạt', toneClass: 'chip-muted', icon: 'event_available' }
  const days = daysUntil(dueAt)
  if (days < 0) return { label: `Trễ ${-days} ngày`, toneClass: 'chip-danger', icon: 'warning' }
  if (days === 0) return { label: 'Hạn hôm nay', toneClass: 'chip-warning', icon: 'schedule' }
  return { label: `Còn ${days} ngày`, toneClass: '', icon: 'schedule' }
}

async function complete(id: string): Promise<void> {
  try {
    await apiRequest('/api/v1/assignments/{assignment_id}', 'patch', {
      path: { assignment_id: id },
      body: { status: 'completed' },
    })
    toast.success('Tuyệt vời! Bạn đã hoàn thành thêm một bài tập.')
    await run()
  } catch (caught) {
    toast.error(caught)
  }
}

onMounted(run)
</script>

<template>
  <AsyncState :loading="loading" :error="error" :rows="5" @retry="run">
    <template v-if="data">
      <div class="grid items-start gap-7 xl:grid-cols-12">
        <!-- ================================================================
             CENTER LEARNING STREAM (8 columns on XL)
             ================================================================ -->
        <div class="space-y-7 xl:col-span-8">
          <!-- 1. Hero Banner (Purple Starburst Card inspired by Reference Image) -->
          <section
            class="relative overflow-hidden rounded-[28px] border-2 border-primary-strong bg-primary p-6 text-on-primary shadow-cta sm:p-8"
            aria-label="Tổng quan mục tiêu học tập hôm nay"
          >
            <!-- Starburst SVG Illustrations matching reference image -->
            <svg
              class="pointer-events-none absolute -top-8 -right-8 size-56 text-on-primary/14"
              viewBox="0 0 200 200"
              fill="currentColor"
              aria-hidden="true"
            >
              <path
                d="M100 0C106 62 138 94 200 100C138 106 106 138 100 200C94 138 62 106 0 100C62 94 94 62 100 0Z"
              />
            </svg>
            <svg
              class="pointer-events-none absolute right-36 bottom-4 size-24 text-on-primary/18"
              viewBox="0 0 120 120"
              fill="currentColor"
              aria-hidden="true"
            >
              <path
                d="M60 0C64 38 82 56 120 60C82 64 64 82 60 120C56 82 38 64 0 60C38 56 56 38 60 0Z"
              />
            </svg>

            <div class="relative z-10 max-w-xl">
              <span
                class="inline-flex items-center gap-2 rounded-full bg-on-primary/20 px-3.5 py-1 text-xs font-extrabold tracking-wider uppercase"
              >
                HỌC TẬP THÔNG MINH • {{ dayLabel(today) }}, {{ formatDate(today) }}
              </span>
              <h1 class="mt-3 text-2xl leading-tight font-extrabold sm:text-3xl">
                {{
                  todayEvents.length
                    ? `Hôm nay bạn có ${todayEvents.length} hoạt động học tập!`
                    : 'Nâng cao kỹ năng tự học mỗi ngày cùng trợ lý AI'
                }}
              </h1>
              <p class="mt-2 text-sm font-medium text-on-primary/90 sm:text-base">
                {{ heroText }}
              </p>

              <div class="mt-6 flex flex-wrap items-center gap-3">
                <!-- Optical alignment: ps-5 pe-3.5 and shifted play triangle per better-ui -->
                <RouterLink
                  to="/chat"
                  class="inline-flex min-h-11 items-center gap-3 rounded-full bg-inverse ps-5 pe-3.5 py-2 text-sm font-extrabold text-on-inverse shadow-xs transition-transform duration-150 ease-out enabled:active:scale-[0.96]"
                >
                  <span>Hỏi trợ lý AI ngay</span>
                  <span
                    class="flex size-7 items-center justify-center rounded-full bg-on-inverse text-inverse"
                  >
                    <svg
                      class="size-3.5 translate-x-px"
                      viewBox="0 0 16 16"
                      fill="currentColor"
                      aria-hidden="true"
                    >
                      <path d="M4 2.5v11l9-5.5-9-5.5z" />
                    </svg>
                  </span>
                </RouterLink>
                <RouterLink
                  to="/calendar"
                  class="inline-flex min-h-11 items-center gap-2 rounded-full border-2 border-on-primary/35 bg-on-primary/10 px-4 py-2 text-sm font-bold text-on-primary hover:bg-on-primary/20"
                >
                  <AppIcon name="calendar_today" :size="17" />
                  Xem lịch trình
                </RouterLink>
              </div>
            </div>
          </section>

          <!-- 2. Three Compact Milestone Pills (Exact "2/8 Watched" + 3-dot link style from Reference) -->
          <section
            class="grid gap-4 sm:grid-cols-3"
            aria-label="Chỉ số học tập thực tế từ hệ thống"
          >
            <div class="card flex items-center gap-3.5 p-4">
              <span
                class="flex size-12 shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary-strong"
              >
                <AppIcon name="notifications_active" :size="21" />
              </span>
              <div class="min-w-0 flex-1">
                <p class="text-xs font-semibold text-ink-3">
                  {{ data.progress.total_courses }} môn đang học
                </p>
                <p class="truncate text-sm font-extrabold text-ink">Học kỳ hiện tại</p>
              </div>
              <RouterLink
                to="/courses"
                class="text-ink-3 hover:text-primary"
                aria-label="Mở danh sách môn học"
              >
                <AppIcon name="more_vert" :size="18" />
              </RouterLink>
            </div>

            <div class="card flex items-center gap-3.5 p-4">
              <span
                class="flex size-12 shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary-strong"
              >
                <AppIcon name="task_alt" :size="21" />
              </span>
              <div class="min-w-0 flex-1">
                <p class="text-xs font-semibold text-ink-3">
                  {{ totalAssignmentsStats.completed }}/{{ totalAssignmentsStats.total }} hoàn thành
                </p>
                <p class="truncate text-sm font-extrabold text-ink">Bài tập các môn</p>
              </div>
              <RouterLink
                to="/assignments"
                class="text-ink-3 hover:text-primary"
                aria-label="Mở danh sách bài tập"
              >
                <AppIcon name="more_vert" :size="18" />
              </RouterLink>
            </div>

            <div class="card flex items-center gap-3.5 p-4">
              <span
                class="flex size-12 shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary-strong"
              >
                <AppIcon name="event_note" :size="21" />
              </span>
              <div class="min-w-0 flex-1">
                <p class="text-xs font-semibold text-ink-3">{{ weekTotal }} sự kiện tuần này</p>
                <p class="truncate text-sm font-extrabold text-ink">
                  {{ todayEvents.length }} việc hôm nay
                </p>
              </div>
              <RouterLink
                to="/calendar"
                class="text-ink-3 hover:text-primary"
                aria-label="Mở lịch học"
              >
                <AppIcon name="more_vert" :size="18" />
              </RouterLink>
            </div>
          </section>

          <!-- 3. Continue Learning Cards ("Continue Watching" 3-card row with circular nav buttons) -->
          <section aria-labelledby="continue-heading">
            <div class="mb-4 flex items-center justify-between gap-3">
              <h2 id="continue-heading" class="text-lg font-extrabold text-ink">
                Tiếp tục ôn tập tài liệu
              </h2>
              <div class="flex items-center gap-2">
                <RouterLink
                  to="/summaries"
                  class="btn-icon btn-icon-sm"
                  aria-label="Xem bản tóm tắt"
                  title="Tóm tắt tài liệu"
                >
                  <AppIcon name="chevron_left" :size="18" />
                </RouterLink>
                <RouterLink
                  to="/documents"
                  class="btn-icon btn-icon-sm bg-primary text-on-primary border-primary"
                  aria-label="Xem tất cả tài liệu"
                  title="Tất cả tài liệu"
                >
                  <AppIcon name="chevron_right" :size="18" />
                </RouterLink>
              </div>
            </div>

            <div
              v-if="!data.documents.length"
              class="card flex flex-col items-center py-8 text-center"
            >
              <span class="text-4xl" aria-hidden="true">📂</span>
              <p class="mt-2 text-base font-extrabold text-ink">
                Chưa có giáo trình nào trong góc học tập
              </p>
              <p class="mt-1 max-w-md text-xs font-medium text-ink-2">
                Tải file PDF, DOCX hoặc TXT lên để trợ lý AI tóm tắt trọng tâm và tạo câu hỏi ôn thi
                cho bạn nhé!
              </p>
              <RouterLink to="/documents" class="btn btn-primary btn-sm mt-4">
                <AppIcon name="upload_file" :size="16" />Tải tài liệu đầu tiên
              </RouterLink>
            </div>

            <div v-else class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <!-- Concentric radius: outer card 24px (p-3.5 = 14px) -> inner banner rounded-xl (12px) -->
              <article
                v-for="(doc, idx) in data.documents"
                :key="doc.id"
                class="card flex flex-col justify-between p-3.5"
              >
                <div>
                  <!-- Illustrated Course Thumbnail Banner with top-right bookmark icon -->
                  <div
                    class="relative flex h-32 flex-col justify-between overflow-hidden rounded-xl p-3.5"
                    :class="subjectTone(idx).bg"
                  >
                    <div class="flex items-center justify-between">
                      <span
                        class="rounded-full px-2.5 py-0.5 text-[10px] font-extrabold uppercase"
                        :class="subjectTone(idx).badge"
                      >
                        {{ fileKind(doc.file_type).label }}
                      </span>
                      <span
                        class="flex size-7 items-center justify-center rounded-full bg-card/80 text-ink-2"
                        aria-hidden="true"
                      >
                        <AppIcon name="bookmark" :size="15" />
                      </span>
                    </div>

                    <div class="flex items-end justify-between">
                      <span class="text-xs font-extrabold" :class="subjectTone(idx).text">
                        {{ doc.page_count ? `${doc.page_count} trang` : 'Tài liệu học tập' }}
                      </span>
                      <svg
                        class="size-12 opacity-30"
                        :class="subjectTone(idx).text"
                        viewBox="0 0 64 64"
                        fill="currentColor"
                        aria-hidden="true"
                      >
                        <path
                          d="M16 8h22l14 14v34a4 4 0 0 1-4 4H16a4 4 0 0 1-4-4V12a4 4 0 0 1 4-4zm20 4v12h12L36 12z"
                        />
                      </svg>
                    </div>
                  </div>

                  <div class="mt-3">
                    <span
                      class="inline-block rounded-full bg-primary-soft px-2.5 py-0.5 text-[10px] font-extrabold tracking-wider text-primary-strong uppercase"
                    >
                      {{ doc.status === 'embedded' ? 'AI READY' : 'PROCESSING' }}
                    </span>
                    <h3 class="mt-2 line-clamp-2 text-sm font-extrabold text-ink">
                      {{ doc.title }}
                    </h3>
                  </div>
                </div>

                <div class="mt-3 pt-2">
                  <ProgressBar
                    :value="doc.status === 'embedded' ? 100 : 45"
                    :tone="doc.status === 'embedded' ? 'primary' : 'success'"
                    :label="`Trạng thái ${doc.title}`"
                  />
                  <!-- Bottom author/meta row matching Reference Image card footer -->
                  <div class="mt-3 flex items-center justify-between gap-2">
                    <div class="flex min-w-0 items-center gap-2">
                      <span
                        class="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-xs font-extrabold text-primary-strong"
                      >
                        {{ firstName.slice(0, 1).toUpperCase() }}
                      </span>
                      <div class="min-w-0">
                        <p class="truncate text-xs font-bold text-ink">
                          {{ auth.user?.full_name || 'Sinh viên' }}
                        </p>
                        <p class="truncate text-[11px] font-medium text-ink-3">
                          {{ formatRelative(doc.updated_at) }}
                        </p>
                      </div>
                    </div>
                    <RouterLink
                      :to="{ path: '/summaries', query: { document: doc.id } }"
                      class="rounded-full bg-primary-soft px-3 py-1 text-[11px] font-extrabold text-primary-strong hover:bg-primary-tint"
                    >
                      Ôn bài
                    </RouterLink>
                  </div>
                </div>
              </article>
            </div>
          </section>

          <!-- 4. Bottom Table Section ("Your Mentor" 4-column table in Reference Image) -->
          <section aria-labelledby="deadline-title">
            <div class="mb-3 flex items-center justify-between gap-3">
              <h2 id="deadline-title" class="text-lg font-extrabold text-ink">
                Bài tập & hạn nộp sắp tới
              </h2>
              <RouterLink
                to="/assignments"
                class="text-xs font-extrabold text-primary underline-offset-4 hover:underline"
              >
                Xem tất cả
              </RouterLink>
            </div>

            <div class="card overflow-hidden p-0">
              <div
                v-if="!nextDeadlines.length"
                class="p-6 text-center text-sm font-bold text-ink-2"
              >
                🎉 Tuyệt vời! Bạn không còn bài tập nào sắp đến hạn.
                <RouterLink
                  to="/assignments"
                  class="ml-2 font-extrabold text-primary hover:underline"
                >
                  Quản lý bài tập →
                </RouterLink>
              </div>

              <div v-else class="overflow-x-auto">
                <table class="w-full border-collapse text-left text-sm">
                  <thead>
                    <tr
                      class="border-b border-line text-[11px] font-extrabold tracking-wider text-ink-3 uppercase"
                    >
                      <th class="px-5 py-3.5">HẠN NỘP & TRẠNG THÁI</th>
                      <th class="px-4 py-3.5">MÔN HỌC</th>
                      <th class="px-4 py-3.5">TIÊU ĐỀ BÀI TẬP</th>
                      <th class="px-5 py-3.5 text-right">THAO TÁC</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-line">
                    <tr v-for="item in nextDeadlines" :key="item.id" class="hover:bg-muted/40">
                      <td class="px-5 py-3.5">
                        <div class="flex items-center gap-3">
                          <button
                            type="button"
                            class="flex size-8 shrink-0 cursor-pointer items-center justify-center rounded-full bg-primary-soft text-primary-strong transition-colors hover:bg-primary hover:text-on-primary"
                            :aria-label="`Đánh dấu hoàn thành: ${item.title}`"
                            @click="complete(item.id)"
                          >
                            <AppIcon name="check" :size="16" />
                          </button>
                          <div>
                            <p class="text-xs font-extrabold text-ink">
                              {{ deadlineChip(item.due_at).label }}
                            </p>
                            <p class="text-[11px] font-medium text-ink-3">
                              {{ item.due_at ? formatDateTime(item.due_at) : 'Không giới hạn' }}
                            </p>
                          </div>
                        </div>
                      </td>
                      <td class="px-4 py-3.5">
                        <span class="chip text-[11px] uppercase">
                          {{ courseLabel(item.course_id) }}
                        </span>
                      </td>
                      <td class="px-4 py-3.5 font-bold text-ink">
                        {{ item.title }}
                      </td>
                      <td class="px-5 py-3.5 text-right">
                        <RouterLink
                          to="/assignments"
                          class="inline-flex rounded-full bg-primary-soft px-3 py-1 text-[11px] font-extrabold text-primary-strong uppercase hover:bg-primary-tint"
                        >
                          CHI TIẾT
                        </RouterLink>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </div>

        <!-- ================================================================
             RIGHT UNIFIED COMPANION PANEL ("Your Profile" column from Reference)
             ================================================================ -->
        <aside
          class="card space-y-6 xl:col-span-4"
          aria-label="Hồ sơ học tập và tiến độ các môn"
        >
          <!-- 1. Top Profile Header + SVG Progress Ring -->
          <div class="text-center">
            <div class="flex items-center justify-between">
              <h2 class="text-base font-extrabold text-ink">Hồ sơ của bạn</h2>
              <RouterLink
                to="/settings/profile"
                class="text-ink-3 hover:text-primary"
                aria-label="Cài đặt hồ sơ"
              >
                <AppIcon name="more_vert" :size="18" />
              </RouterLink>
            </div>

            <!-- SVG Progress Ring wrapping User Avatar -->
            <div class="relative mx-auto mt-5 flex size-28 items-center justify-center">
              <svg class="size-full -rotate-90" viewBox="0 0 100 100" aria-hidden="true">
                <circle
                  cx="50"
                  cy="50"
                  r="42"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="7"
                  class="text-muted-strong"
                />
                <circle
                  cx="50"
                  cy="50"
                  r="42"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="7"
                  stroke-linecap="round"
                  class="text-primary transition-all duration-500"
                  :stroke-dasharray="RING_CIRCUMFERENCE"
                  :stroke-dashoffset="ringDashOffset"
                />
              </svg>
              <div
                class="absolute flex size-20 items-center justify-center rounded-full bg-primary-soft text-2xl font-extrabold text-primary-strong"
              >
                {{ (auth.user?.full_name || 'SV').slice(0, 1).toUpperCase() }}
              </div>
              <span
                class="absolute -bottom-1 rounded-full border-2 border-card bg-primary px-2.5 py-0.5 text-[11px] font-extrabold text-on-primary tabular-nums"
              >
                {{ overallPercent }}%
              </span>
            </div>

            <h3 class="mt-4 text-base font-extrabold text-ink">
              {{ greetingByHour }}, {{ firstName }} 👋
            </h3>
            <p class="mx-auto mt-1 max-w-[230px] text-xs font-medium text-ink-3">
              Tiếp tục hành trình tự học và hoàn thành mục tiêu học kỳ của bạn!
            </p>

            <!-- 3 Quick Circular Action Buttons matching reference image -->
            <div class="mt-4 flex items-center justify-center gap-3.5">
              <RouterLink
                to="/notifications"
                class="btn-icon"
                aria-label="Xem thông báo"
                title="Thông báo"
              >
                <AppIcon name="notifications" :size="18" />
              </RouterLink>
              <RouterLink
                to="/plans"
                class="btn-icon"
                aria-label="Kế hoạch học tập"
                title="Kế hoạch học tập"
              >
                <AppIcon name="checklist" :size="18" />
              </RouterLink>
              <RouterLink
                to="/settings/quota"
                class="btn-icon"
                aria-label="Hạn mức AI"
                title="Hạn mức AI"
              >
                <AppIcon name="smart_toy" :size="18" />
              </RouterLink>
            </div>

            <!-- Multi-tone Stacked Purple Bar Chart (Exact visual from Reference Image) -->
            <div class="mt-6 rounded-2xl bg-surface p-4 text-left">
              <div class="flex items-center justify-between text-xs font-extrabold">
                <span class="text-ink-2">Hoạt động 7 ngày</span>
                <span class="text-primary tabular-nums">{{ weekTotal }} sự kiện</span>
              </div>
              <div
                class="mt-4 grid h-24 grid-cols-7 items-end gap-2.5"
                role="img"
                :aria-label="`Biểu đồ ${weekTotal} sự kiện trong tuần`"
              >
                <div
                  v-for="bar in weekBars"
                  :key="bar.day.toISOString()"
                  class="flex h-full flex-col justify-end"
                >
                  <div
                    class="flex w-full flex-col overflow-hidden rounded-t-lg transition-all"
                    :style="{ height: `${bar.height}%` }"
                  >
                    <span class="h-1/3 w-full bg-primary-soft" />
                    <span class="h-1/3 w-full bg-primary-tint" />
                    <span
                      class="h-1/3 w-full"
                      :class="bar.isToday || bar.count > 0 ? 'bg-primary' : 'bg-muted-strong'"
                    />
                  </div>
                </div>
              </div>
              <div class="mt-2 grid grid-cols-7 gap-1 text-center text-[10px] font-bold text-ink-3">
                <span
                  v-for="bar in weekBars"
                  :key="bar.day.toISOString()"
                  :class="bar.isToday ? 'font-extrabold text-primary' : ''"
                >
                  {{ shortDayLabel(bar.day) }}
                </span>
              </div>
            </div>
          </div>

          <!-- 2. Course Progress List ("Your Mentor" rows with solid purple pill button & See All pill) -->
          <div class="border-t border-line pt-5">
            <div class="flex items-center justify-between gap-2">
              <h2 id="progress-title" class="text-base font-extrabold text-ink">
                Môn học của bạn
              </h2>
              <RouterLink
                to="/courses"
                class="flex size-7 items-center justify-center rounded-full border border-line text-ink-2 hover:border-primary hover:text-primary"
                aria-label="Thêm hoặc quản lý môn học"
              >
                <AppIcon name="add" :size="15" />
              </RouterLink>
            </div>

            <div
              v-if="atRiskCourses[0]"
              class="mt-3 flex items-start gap-2 rounded-2xl bg-danger-soft p-3 text-xs font-bold text-danger"
            >
              <AppIcon name="warning" :size="16" class="shrink-0" />
              <span>
                Môn <strong>{{ atRiskCourses[0].course_name }}</strong> cần ưu tiên ({{
                  Math.round(atRiskCourses[0].progress_percent)
                }}%)
              </span>
            </div>

            <p
              v-if="!data.progress.courses.length"
              class="py-6 text-center text-xs font-bold text-ink-2"
            >
              Chưa có môn học nào.
            </p>

            <ul v-else class="mt-3 divide-y divide-line">
              <li
                v-for="(course, idx) in data.progress.courses.slice(0, 5)"
                :key="course.course_id"
                class="flex items-center justify-between gap-2.5 py-3 first:pt-1 last:pb-1"
              >
                <div class="flex min-w-0 items-center gap-2.5">
                  <span
                    class="flex size-9 shrink-0 items-center justify-center rounded-full text-xs font-extrabold"
                    :class="subjectTone(idx).bg + ' ' + subjectTone(idx).text"
                  >
                    {{ course.course_name.slice(0, 1).toUpperCase() }}
                  </span>
                  <div class="min-w-0">
                    <p class="truncate text-xs font-extrabold text-ink">
                      {{ course.course_name }}
                    </p>
                    <p class="text-[11px] font-medium text-ink-3">
                      {{ course.assignments_completed }}/{{ course.assignments_total }} bài tập •
                      {{ Math.round(course.progress_percent) }}%
                    </p>
                  </div>
                </div>
                <RouterLink
                  to="/courses"
                  class="shrink-0 rounded-full bg-primary px-3 py-1 text-[11px] font-bold text-on-primary hover:bg-primary-hover"
                >
                  Học ngay
                </RouterLink>
              </li>
            </ul>

            <!-- Soft lavender full-width pill button ("See All" in Reference Image) -->
            <RouterLink
              to="/courses"
              class="mt-4 flex min-h-10 w-full items-center justify-center rounded-full bg-primary-soft text-xs font-extrabold text-primary-strong transition-colors hover:bg-primary-tint"
            >
              Xem tất cả ({{ data.progress.total_courses }})
            </RouterLink>
          </div>

          <!-- 3. Compact Today Schedule & Plan Badge -->
          <div class="border-t border-line pt-4">
            <div class="flex items-center justify-between text-xs font-extrabold">
              <span class="text-ink">Lịch hôm nay</span>
              <span class="chip py-0.5 text-[11px]">Gói {{ data.subscription.plan_name }}</span>
            </div>
            <p v-if="!todayEvents.length" class="mt-2 text-xs font-medium text-ink-3">
              Chưa có lịch hẹn nào trong hôm nay.
            </p>
            <ul v-else class="mt-2.5 space-y-1.5">
              <li
                v-for="event in todayEvents"
                :key="`${event.event_type}-${event.id}`"
                class="flex items-center justify-between gap-2 rounded-xl bg-surface px-3 py-2 text-xs font-bold"
              >
                <span class="truncate text-ink">{{ event.title }}</span>
                <span class="text-primary tabular-nums">{{ formatTime(event.start_time) }}</span>
              </li>
            </ul>
            <div class="mt-3 flex items-center justify-between text-[11px] font-bold text-ink-3">
              <span>{{
                data.subscription.ends_at
                  ? `Hết hạn ${formatDate(data.subscription.ends_at)}`
                  : 'Không giới hạn ngày'
              }}</span>
              <RouterLink to="/settings/quota" class="text-primary hover:underline">
                {{ isPro ? 'Chi tiết Pro' : 'Nâng cấp Pro →' }}
              </RouterLink>
            </div>
          </div>
        </aside>
      </div>
    </template>
  </AsyncState>
</template>
