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
  formatRelative,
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
        <!-- Page Header (Tiêu đề, mô tả ngắn, 1 hành động chính) -->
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
            <!-- 1 Primary Action of the Page -->
            <RouterLink to="/chat" class="btn btn-primary btn-sm">
              <AppIcon name="smart_toy" :size="16" />
              <span>Hỏi đáp AI ngay</span>
            </RouterLink>
          </div>
        </div>

        <!-- Main Learning Stream Layout (Full-width, thoáng đãng) -->
        <div class="space-y-6">
          <!-- BLOCK 1: Hero Banner (Việc nên làm tiếp) -->
            <section
              class="relative overflow-hidden rounded-xl bg-gradient-to-br from-primary via-primary-hover to-primary-strong p-6 text-on-primary shadow-card sm:p-7"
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
                    class="inline-flex items-center gap-2.5 rounded-lg bg-white px-4 py-2 text-xs font-semibold text-primary shadow-xs transition-transform duration-150 hover:-translate-y-0.5 active:scale-[0.98]"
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

            <!-- BLOCK 5: Tiến độ môn học (Course Progress Cards) -->
            <section class="card p-5 space-y-4" aria-label="Tiến độ môn học">
              <div class="flex items-center justify-between border-b border-line/60 pb-3">
                <div class="flex items-center gap-2.5">
                  <span class="flex size-8 items-center justify-center rounded-full bg-primary-soft text-primary font-bold text-xs">
                    {{ overallPercent }}%
                  </span>
                  <div>
                    <h2 class="text-sm font-bold text-ink uppercase tracking-wider">Tiến độ môn học</h2>
                    <p class="text-[11px] font-normal text-ink-3">Học kỳ hiện tại • {{ data.progress.total_courses }} môn học</p>
                  </div>
                </div>
                <RouterLink to="/courses" class="text-xs font-semibold text-primary hover:underline">
                  Tất cả môn ({{ data.progress.total_courses }}) →
                </RouterLink>
              </div>

              <div v-if="!data.progress.courses.length" class="py-4 text-center text-xs text-ink-3">
                Chưa có môn học nào được đăng ký.
              </div>

              <div v-else class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <div
                  v-for="course in data.progress.courses"
                  :key="course.course_id"
                  class="rounded-xl border border-line/60 bg-surface/50 p-3.5 space-y-2.5 hover:border-primary/40 transition-colors"
                >
                  <div class="flex items-center justify-between gap-2">
                    <span class="truncate text-xs font-bold text-ink" :title="course.course_name">
                      {{ course.course_name }}
                    </span>
                    <span class="text-[11px] font-semibold text-primary tabular-nums">
                      {{ Math.round(course.progress_percent) }}%
                    </span>
                  </div>
                  <ProgressBar
                    :value="Math.round(course.progress_percent)"
                    tone="primary"
                    :label="`Tiến độ môn ${course.course_name}`"
                  />
                  <div class="flex items-center justify-between text-[11px] text-ink-3 pt-0.5">
                    <span>{{ course.assignments_completed }}/{{ course.assignments_total }} bài tập</span>
                    <RouterLink :to="`/courses/${course.course_id}`" class="text-primary hover:underline font-medium">
                      Chi tiết →
                    </RouterLink>
                  </div>
                </div>
              </div>
            </section>
        </div>
      </div>
    </template>
  </AsyncState>
</template>
