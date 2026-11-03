<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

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
  formatRelative,
  startOfWeek,
  toIsoDate,
} from '@/utils/format'
import { fileKind } from '@/utils/labels'

const auth = useAuthStore()
const toast = useToast()

// Collapsible state for right panel on screens >= 1280px (default expanded)
const showRightPanel = ref(true)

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
  return 'Hôm nay lịch học khá thoáng! Hãy tranh thủ đọc tiếp giáo trình hoặc luyện một bộ câu hỏi cùng trợ lý AI.'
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
    height: item.count ? Math.max(30, (item.count / max) * 100) : 18,
  }))
})

const weekTotal = computed(() => weekBars.value.reduce((total, bar) => total + bar.count, 0))

function courseLabel(id: string): string {
  return data.value?.courses.find((course) => course.id === id)?.name ?? 'Môn học chung'
}

function deadlineChip(dueAt?: string | null): { label: string; toneClass: string } {
  if (!dueAt) return { label: 'Linh hoạt', toneClass: 'chip-muted' }
  const days = daysUntil(dueAt)
  if (days < 0) return { label: `Trễ ${-days} ngày`, toneClass: 'chip-danger' }
  if (days === 0) return { label: 'Hạn hôm nay', toneClass: 'chip-warning' }
  return { label: `Còn ${days} ngày`, toneClass: 'chip-info' }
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
  <AsyncState :loading="loading" :error="error" :rows="6" @retry="run">
    <template v-if="data">
      <div class="space-y-6">
        <!-- Page Header (Tiêu đề, mô tả ngắn, 1 hành động chính + toggle panel) -->
        <div class="flex flex-wrap items-center justify-between gap-4 border-b border-line/60 pb-4">
          <div>
            <h1 class="text-2xl font-bold tracking-tight text-ink sm:text-3xl">
              Góc học tập của {{ firstName }}
            </h1>
            <p class="mt-1 text-xs font-normal text-ink-3">
              {{ dayLabel(today) }}, {{ formatDate(today) }} • Tiến độ tổng quan và các việc cần ưu tiên hôm nay.
            </p>
          </div>

          <div class="flex items-center gap-3">
            <!-- Toggle Right Panel Button (only on >=1280px) -->
            <button
              type="button"
              class="btn btn-muted btn-sm hidden xl:inline-flex"
              :aria-expanded="showRightPanel"
              @click="showRightPanel = !showRightPanel"
            >
              <AppIcon :name="showRightPanel ? 'side_navigation' : 'dock_to_right'" :size="16" />
              <span>{{ showRightPanel ? 'Thu gọn hồ sơ' : 'Mở xem hồ sơ' }}</span>
            </button>

            <!-- 1 Primary Action of the Page -->
            <RouterLink to="/chat" class="btn btn-primary btn-sm">
              <AppIcon name="smart_toy" :size="16" />
              <span>Hỏi đáp AI ngay</span>
            </RouterLink>
          </div>
        </div>

        <!-- Main Responsive Layout (Center Stream + Collapsible Right Panel) -->
        <div class="grid items-start gap-6" :class="showRightPanel ? 'xl:grid-cols-12' : 'grid-cols-1'">
          <!-- ================================================================
               CENTER LEARNING STREAM (Exactly 4 logical blocks, no clutter)
               ================================================================ -->
          <div class="space-y-6" :class="showRightPanel ? 'xl:col-span-8' : 'col-span-1'">
            <!-- BLOCK 1: Hero Banner (Việc nên làm tiếp) -->
            <section
              class="relative overflow-hidden rounded-card bg-gradient-to-r from-primary via-[#5229db] to-[#4300CF] p-6 text-on-primary shadow-card sm:p-8"
              aria-label="Tổng quan nhiệm vụ học tập"
            >
              <!-- Ambient Subtle Starburst Motif -->
              <svg
                class="pointer-events-none absolute -top-8 -right-8 size-48 text-white/10"
                viewBox="0 0 100 100"
                fill="currentColor"
                aria-hidden="true"
              >
                <path d="M50 0 C54 36 64 46 100 50 C64 54 54 64 50 100 C46 64 36 54 0 50 C36 46 46 36 50 0 Z" />
              </svg>

              <div class="relative z-10 max-w-xl">
                <span class="inline-flex items-center gap-1.5 rounded-full bg-white/20 px-3 py-1 text-xs font-semibold tracking-wider text-white uppercase backdrop-blur-xs">
                  <AppIcon name="stars" :size="14" />
                  MỤC TIÊU HỌC TẬP HÔM NAY
                </span>

                <h2 class="mt-3 text-xl font-bold leading-snug sm:text-2xl text-white">
                  {{
                    todayEvents.length
                      ? `Bạn có ${todayEvents.length} hoạt động học tập cần hoàn thành`
                      : 'Lịch học hôm nay đang rất thông thoáng!'
                  }}
                </h2>

                <p class="mt-2 text-xs font-normal text-white/85 sm:text-sm leading-relaxed">
                  {{ heroText }}
                </p>

                <div class="mt-5">
                  <RouterLink
                    to="/chat"
                    class="inline-flex items-center gap-2.5 rounded-full bg-white px-5 py-2.5 text-xs font-bold text-primary shadow-xs transition-transform duration-150 hover:-translate-y-0.5 active:scale-[0.98]"
                  >
                    <span>Hỏi trợ lý giáo trình</span>
                    <AppIcon name="arrow_forward" :size="15" />
                  </RouterLink>
                </div>
              </div>
            </section>

            <!-- BLOCK 2: Tối đa 3 thẻ số liệu (3 Metric Cards - Real Data from DB) -->
            <section
              class="grid gap-4 sm:grid-cols-3"
              aria-label="Chỉ số học tập thực tế"
            >
              <RouterLink
                to="/courses"
                class="card flex items-center gap-3.5 p-4.5 transition-colors hover:border-primary/40 group"
              >
                <span class="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-primary-soft text-primary transition-colors group-hover:bg-primary group-hover:text-white">
                  <AppIcon name="menu_book" :size="20" />
                </span>
                <div class="min-w-0 flex-1">
                  <p class="text-[11px] font-medium text-ink-3">Học kỳ hiện tại</p>
                  <p class="truncate text-sm font-bold text-ink">
                    {{ data.progress.total_courses }} môn học
                  </p>
                </div>
                <AppIcon name="chevron_right" :size="18" class="text-ink-3 group-hover:text-primary transition-colors" />
              </RouterLink>

              <RouterLink
                to="/assignments"
                class="card flex items-center gap-3.5 p-4.5 transition-colors hover:border-primary/40 group"
              >
                <span class="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-success-soft text-success transition-colors group-hover:bg-success group-hover:text-white">
                  <AppIcon name="task_alt" :size="20" />
                </span>
                <div class="min-w-0 flex-1">
                  <p class="text-[11px] font-medium text-ink-3">Tiến độ bài tập</p>
                  <p class="truncate text-sm font-bold text-ink">
                    {{ totalAssignmentsStats.completed }}/{{ totalAssignmentsStats.total }} hoàn thành
                  </p>
                </div>
                <AppIcon name="chevron_right" :size="18" class="text-ink-3 group-hover:text-primary transition-colors" />
              </RouterLink>

              <RouterLink
                to="/calendar"
                class="card flex items-center gap-3.5 p-4.5 transition-colors hover:border-primary/40 group"
              >
                <span class="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-info-soft text-info transition-colors group-hover:bg-info group-hover:text-white">
                  <AppIcon name="event_note" :size="20" />
                </span>
                <div class="min-w-0 flex-1">
                  <p class="text-[11px] font-medium text-ink-3">{{ weekTotal }} sự kiện tuần</p>
                  <p class="truncate text-sm font-bold text-ink">
                    {{ todayEvents.length }} việc hôm nay
                  </p>
                </div>
                <AppIcon name="chevron_right" :size="18" class="text-ink-3 group-hover:text-primary transition-colors" />
              </RouterLink>
            </section>

            <!-- BLOCK 3: 1 hàng thẻ nội dung (Tài liệu ôn tập gần nhất) -->
            <section aria-labelledby="continue-heading">
              <div class="mb-3 flex items-center justify-between gap-3">
                <h2 id="continue-heading" class="text-base font-bold text-ink">
                  Tiếp tục ôn tập giáo trình
                </h2>
                <RouterLink
                  to="/documents"
                  class="text-xs font-semibold text-primary hover:underline transition-colors"
                >
                  Xem kho tài liệu →
                </RouterLink>
              </div>

              <div
                v-if="!data.documents.length"
                class="card flex flex-col items-center py-8 text-center"
              >
                <span class="flex size-12 items-center justify-center rounded-2xl bg-muted text-2xl" aria-hidden="true">
                  📂
                </span>
                <p class="mt-3 text-sm font-bold text-ink">
                  Chưa có giáo trình nào trong góc học tập
                </p>
                <p class="mt-1 max-w-sm text-xs font-normal text-ink-3">
                  Tải tài liệu PDF hoặc DOCX để trợ lý AI lập chỉ mục RAG và tóm tắt giúp bạn nhé.
                </p>
                <RouterLink to="/documents" class="btn btn-primary btn-sm mt-4">
                  <AppIcon name="upload_file" :size="16" />
                  <span>Tải giáo trình đầu tiên</span>
                </RouterLink>
              </div>

              <div v-else class="grid gap-4 sm:grid-cols-3">
                <article
                  v-for="doc in data.documents"
                  :key="doc.id"
                  class="card flex flex-col justify-between p-4 transition-all duration-150 hover:shadow-md"
                >
                  <div>
                    <div class="flex items-center justify-between gap-2">
                      <span class="chip text-[10px] py-0.5">
                        {{ fileKind(doc.file_type).label }}
                      </span>
                      <span
                        class="text-[11px] font-medium text-ink-3"
                      >
                        {{ doc.page_count ? `${doc.page_count} trang` : 'Tài liệu' }}
                      </span>
                    </div>

                    <h3 class="mt-2.5 line-clamp-2 text-sm font-bold text-ink" :title="doc.title">
                      {{ doc.title }}
                    </h3>

                    <p class="mt-1 text-[11px] font-normal text-ink-3">
                      Cập nhật {{ formatRelative(doc.updated_at) }}
                    </p>
                  </div>

                  <div class="mt-4 border-t border-line/60 pt-3">
                    <div class="flex items-center justify-between gap-2">
                      <span class="inline-flex items-center gap-1 text-[11px] font-medium" :class="doc.status === 'embedded' ? 'text-success' : 'text-warning'">
                        <AppIcon :name="doc.status === 'embedded' ? 'check_circle' : 'pending'" :size="14" />
                        <span>{{ doc.status === 'embedded' ? 'AI Ready' : 'Đang xử lý' }}</span>
                      </span>

                      <RouterLink
                        :to="{ path: '/summaries', query: { document: doc.id } }"
                        class="btn btn-soft btn-sm text-[11px] py-1 px-3 min-h-8"
                      >
                        <span>Ôn bài</span>
                      </RouterLink>
                    </div>
                  </div>
                </article>
              </div>
            </section>

            <!-- BLOCK 4: 1 danh sách/bảng (Bài tập & hạn nộp sắp tới) -->
            <section aria-labelledby="deadline-heading">
              <div class="mb-3 flex items-center justify-between gap-3">
                <h2 id="deadline-heading" class="text-base font-bold text-ink">
                  Bài tập & hạn nộp sắp tới
                </h2>
                <RouterLink
                  to="/assignments"
                  class="text-xs font-semibold text-primary hover:underline transition-colors"
                >
                  Tất cả bài tập →
                </RouterLink>
              </div>

              <div class="card overflow-hidden p-0">
                <div
                  v-if="!nextDeadlines.length"
                  class="p-6 text-center text-xs font-normal text-ink-3"
                >
                  🎉 Không còn bài tập nào sắp đến hạn. Bạn đang bám sát tiến độ rất tốt!
                </div>

                <div v-else class="overflow-x-auto">
                  <table class="data-table">
                    <thead>
                      <tr>
                        <th class="w-12 text-center">Xong</th>
                        <th>Bài tập</th>
                        <th>Môn học</th>
                        <th>Hạn nộp</th>
                        <th class="text-right">Chi tiết</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="item in nextDeadlines" :key="item.id" class="hover:bg-muted/40">
                        <td class="text-center">
                          <button
                            type="button"
                            class="inline-flex size-6 cursor-pointer items-center justify-center rounded-full border border-line text-ink-3 hover:border-success hover:bg-success hover:text-white transition-colors"
                            :aria-label="`Đánh dấu hoàn thành: ${item.title}`"
                            @click="complete(item.id)"
                          >
                            <AppIcon name="check" :size="14" />
                          </button>
                        </td>
                        <td class="font-medium text-ink">
                          {{ item.title }}
                        </td>
                        <td>
                          <span class="chip chip-muted text-[11px]">
                            {{ courseLabel(item.course_id) }}
                          </span>
                        </td>
                        <td>
                          <span class="chip text-[11px]" :class="deadlineChip(item.due_at).toneClass">
                            {{ deadlineChip(item.due_at).label }}
                          </span>
                        </td>
                        <td class="text-right">
                          <RouterLink
                            to="/assignments"
                            class="text-xs font-semibold text-primary hover:underline"
                          >
                            Xem
                          </RouterLink>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
            </section>

            <!-- Tablet & Mobile Quick Access Card (Đảm bảo thông tin tiến độ môn học, thông báo, hạn mức AI truy cập dễ dàng) -->
            <section class="xl:hidden card p-5 space-y-4" aria-label="Tiến độ môn học và lối tắt nhanh">
              <div class="flex items-center justify-between border-b border-line/60 pb-3">
                <div class="flex items-center gap-2.5">
                  <span class="flex size-8 items-center justify-center rounded-full bg-primary-soft text-primary font-bold text-xs">
                    {{ overallPercent }}%
                  </span>
                  <div>
                    <h3 class="text-xs font-bold text-ink uppercase tracking-wider">Tiến độ môn học</h3>
                    <p class="text-[11px] font-normal text-ink-3">Kỳ học hiện tại</p>
                  </div>
                </div>
                <RouterLink to="/courses" class="text-xs font-semibold text-primary hover:underline">
                  Tất cả môn ({{ data.progress.total_courses }}) →
                </RouterLink>
              </div>

              <ul class="space-y-2.5">
                <li
                  v-for="course in data.progress.courses.slice(0, 3)"
                  :key="course.course_id"
                  class="rounded-xl border border-line/60 bg-surface/50 p-3"
                >
                  <div class="flex items-center justify-between gap-2">
                    <span class="truncate text-xs font-bold text-ink">{{ course.course_name }}</span>
                    <span class="text-[11px] font-semibold text-primary tabular-nums">{{ Math.round(course.progress_percent) }}%</span>
                  </div>
                  <div class="mt-2">
                    <ProgressBar
                      :value="Math.round(course.progress_percent)"
                      tone="primary"
                      :label="`Tiến độ môn ${course.course_name}`"
                    />
                  </div>
                </li>
              </ul>

              <div class="flex items-center justify-around border-t border-line/60 pt-3 text-xs font-medium">
                <RouterLink to="/notifications" class="flex items-center gap-1.5 text-ink-2 hover:text-primary">
                  <AppIcon name="notifications" :size="16" />
                  <span>Thông báo</span>
                </RouterLink>
                <RouterLink to="/plans" class="flex items-center gap-1.5 text-ink-2 hover:text-primary">
                  <AppIcon name="checklist" :size="16" />
                  <span>Kế hoạch</span>
                </RouterLink>
                <RouterLink to="/settings/quota" class="flex items-center gap-1.5 text-ink-2 hover:text-primary">
                  <AppIcon name="smart_toy" :size="16" />
                  <span>Hạn mức AI</span>
                </RouterLink>
              </div>
            </section>
          </div>

          <!-- ================================================================
               COLLAPSIBLE RIGHT COMPANION PANEL (Hồ sơ, Lời chào, Thống kê)
               CHỈ hiện từ 1280px (xl) trở lên và có thể thu gọn per user spec.
               Tối đa 3 khối: 1) Hồ sơ & Vòng tiến độ, 2) 3 Nút tắt nhanh, 3) Tiến độ môn học.
               ================================================================ -->
          <aside
            v-if="showRightPanel"
            class="hidden xl:block card space-y-6 xl:col-span-4"
            aria-label="Hồ sơ học tập cá nhân"
          >
            <!-- KHỐI 1: Profile Greeting & SVG Progress Ring -->
            <div class="text-center pb-2">
              <div class="flex items-center justify-between">
                <span class="text-xs font-semibold text-ink-3 uppercase tracking-wider">HỒ SƠ CỦA BẠN</span>
                <RouterLink
                  to="/settings/profile"
                  class="btn-icon btn-icon-sm"
                  aria-label="Chỉnh sửa hồ sơ"
                  title="Chỉnh sửa hồ sơ"
                >
                  <AppIcon name="edit" :size="15" />
                </RouterLink>
              </div>

              <!-- Concentric Avatar with Progress Ring -->
              <div class="relative mx-auto mt-4 flex size-24 items-center justify-center">
                <svg class="size-full -rotate-90" viewBox="0 0 100 100" aria-hidden="true">
                  <circle
                    cx="50"
                    cy="50"
                    r="42"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="6"
                    class="text-muted"
                  />
                  <circle
                    cx="50"
                    cy="50"
                    r="42"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="6"
                    stroke-linecap="round"
                    class="text-primary transition-all duration-500"
                    :stroke-dasharray="RING_CIRCUMFERENCE"
                    :stroke-dashoffset="ringDashOffset"
                  />
                </svg>
                <div class="absolute flex size-18 items-center justify-center rounded-full bg-primary-soft text-xl font-bold text-primary">
                  {{ (auth.user?.full_name || 'SV').slice(0, 1).toUpperCase() }}
                </div>
                <span class="absolute -bottom-1 rounded-full border border-line bg-card px-2 py-0.5 text-[10px] font-bold text-primary shadow-xs">
                  {{ overallPercent }}%
                </span>
              </div>

              <h3 class="mt-3 text-base font-bold text-ink">
                {{ greetingByHour }}, {{ firstName }} 👋
              </h3>
              <p class="mx-auto mt-0.5 max-w-[240px] text-xs font-normal text-ink-3">
                Kiên trì mỗi ngày để đạt kết quả xuất sắc trong kỳ học này!
              </p>
            </div>

            <!-- KHỐI 2: Quick Circular Shortcut Actions -->
            <div class="border-t border-line/60 pt-4 text-center">
              <p class="text-[11px] font-semibold text-ink-3 uppercase tracking-wider mb-3">LỐI TẮT NHANH</p>
              <div class="flex items-center justify-center gap-3">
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
            </div>

            <!-- KHỐI 3: Course Progress List (Real Courses from DB) -->
            <div class="border-t border-line/60 pt-4">
              <div class="flex items-center justify-between gap-2">
                <h4 class="text-xs font-semibold text-ink-3 uppercase tracking-wider">
                  TIẾN ĐỘ MÔN HỌC
                </h4>
                <RouterLink
                  to="/courses"
                  class="text-xs font-medium text-primary hover:underline"
                >
                  Tất cả
                </RouterLink>
              </div>

              <p
                v-if="!data.progress.courses.length"
                class="py-4 text-center text-xs font-normal text-ink-3"
              >
                Chưa có môn học nào được đăng ký.
              </p>

              <ul v-else class="mt-3 space-y-2.5">
                <li
                  v-for="course in data.progress.courses.slice(0, 4)"
                  :key="course.course_id"
                  class="rounded-xl border border-line/60 bg-surface/50 p-3"
                >
                  <div class="flex items-center justify-between gap-2">
                    <span class="truncate text-xs font-bold text-ink">
                      {{ course.course_name }}
                    </span>
                    <span class="text-[11px] font-semibold text-primary tabular-nums">
                      {{ Math.round(course.progress_percent) }}%
                    </span>
                  </div>
                  <div class="mt-2">
                    <ProgressBar
                      :value="Math.round(course.progress_percent)"
                      tone="primary"
                      :label="`Tiến độ môn ${course.course_name}`"
                    />
                  </div>
                </li>
              </ul>

              <RouterLink
                to="/courses"
                class="mt-4 btn btn-muted btn-sm w-full justify-center"
              >
                <span>Xem tất cả môn học ({{ data.progress.total_courses }})</span>
              </RouterLink>
            </div>
          </aside>
        </div>
      </div>
    </template>
  </AsyncState>
</template>
