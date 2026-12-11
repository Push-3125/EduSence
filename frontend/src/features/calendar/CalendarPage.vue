<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import {
  Clock,
  ChevronLeft,
  ChevronRight,
  Calendar as CalendarIcon,
  BookOpen,
  AlertCircle,
  GraduationCap,
  Sparkles,
  Table as TableIcon,
  List as ListIcon,
  Info,
  RotateCw,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Badge from '../../components/ui/Badge.vue';
import Button from '../../components/ui/Button.vue';
import { useUIStore } from '../../stores/ui';
import { useCalendarEvents } from './composables';
import type { CalendarEventResponse } from '../../types';
import {
  TIME_SLOTS,
  addDays,
  formatWeekRangeLabel,
  getWeekApiBounds,
  getWeekDays,
  getWeekStart,
  isSameWeek,
  matchEventToDayAndSlot,
  parseDateInputValue,
  toLocalDateKey,
} from './calendarUtils';

// Helper rút gọn mô tả sự kiện trên lịch (tránh đổ toàn bộ nội dung markdown dài của đồ án vào modal/list)
function formatShortEventDescription(description?: string | null): string | null {
  if (!description) return null;
  const summaryMatch = description.match(/\*{0,2}Tóm tắt nội dung\s*:\*{0,2}\s*([^\n]+)/i);
  const raw = summaryMatch?.[1]
    ? summaryMatch[1]
    : description
        .replace(/```[\s\S]*?```/g, ' ')
        .replace(/\|[^\n]*\|/g, ' ')
        .replace(/^\s*#{1,6}\s*[^\n]*$/gm, ' ')
        .replace(/^\s*\d+\)\s*[^\n]*$/gm, ' ');

  const cleaned = raw.replace(/[#>*`|]+/g, ' ').replace(/\s+/g, ' ').trim();
  if (!cleaned) return null;
  return cleaned.length > 160 ? `${cleaned.slice(0, 157)}...` : cleaned;
}

// Helper lấy màu hiển thị ưu tiên color từ API; nếu null mới dùng màu mặc định theo loại
function getEventColor(ev: CalendarEventResponse): string {
  if (ev.color) return ev.color;
  switch (ev.event_type) {
    case 'class_session':
      return '#7C3AED';
    case 'exam':
      return '#EF4444';
    case 'study_plan_item':
      return '#EDE9FE';
    default:
      return '#7C3AED';
  }
}

const uiStore = useUIStore();
const viewMode = ref<'table' | 'list'>('table');
const filterType = ref<
  'all' | 'class_session' | 'exam' | 'study_plan_item'
>('all');
const selectedEvent = ref<CalendarEventResponse | null>(null);
const selectedDate = ref<Date>(new Date());

const today = new Date();
const weekStart = computed(() => getWeekStart(selectedDate.value));
const weekDays = computed(() => getWeekDays(weekStart.value, today));
const weekApiBounds = computed(() => getWeekApiBounds(weekStart.value));
const isCurrentWeek = computed(() => isSameWeek(weekStart.value, today));
const selectedDateKey = computed(() => toLocalDateKey(selectedDate.value));

const {
  data: calendarData,
  isLoading,
  isError,
  error,
  refetch,
} = useCalendarEvents(weekApiBounds);

watch(isError, (errFlag) => {
  if (errFlag) {
    uiStore.addToast({
      title: 'Lỗi tải thời khóa biểu',
      description: (error.value as Error)?.message || 'Vui lòng kiểm tra lại kết nối.',
      variant: 'error',
    });
  }
});

const handleKeyDown = (e: KeyboardEvent) => {
  if (e.key === 'Escape' && selectedEvent.value) {
    selectedEvent.value = null;
  }
};

onMounted(() => {
  window.addEventListener('keydown', handleKeyDown);
});

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeyDown);
});

const allEvents = computed(() => calendarData.value?.events ?? []);

// Lọc theo loại sự kiện (hỗ trợ đủ 4 event_type) và sắp xếp theo thời gian bắt đầu
const filteredEvents = computed(() =>
  allEvents.value
    .filter((ev) => {
      if (filterType.value === 'all') return true;
      return ev.event_type === filterType.value;
    })
    .slice()
    .sort((a, b) => new Date(a.start_time).getTime() - new Date(b.start_time).getTime())
);

const getEventsInCell = (dateKey: string, slotId: (typeof TIME_SLOTS)[number]['id']) =>
  filteredEvents.value.filter((ev) => matchEventToDayAndSlot(ev, dateKey, slotId));

const getEventTypeBadgeMeta = (type: string) => {
  switch (type) {
    case 'class_session':
      return { variant: 'lavender' as const, label: 'Lớp học' };
    case 'exam':
      return { variant: 'danger' as const, label: 'Lịch thi' };
    case 'study_plan_item':
      return { variant: 'primary' as const, label: 'Chặng ôn tập' };
    default:
      return { variant: 'neutral' as const, label: type };
  }
};

const handleDateInputChange = (event: Event) => {
  const input = event.target as HTMLInputElement;
  const parsed = parseDateInputValue(input.value);
  if (parsed) {
    selectedDate.value = parsed;
  }
};

const formatTimeVN = (iso: string) =>
  new Date(iso).toLocaleTimeString('vi-VN', {
    hour: '2-digit',
    minute: '2-digit',
  });

const formatDateVN = (iso: string) => new Date(iso).toLocaleDateString('vi-VN');
</script>

<template>
  <div class="space-y-6">
    <!-- Top Header Card -->
    <div
      class="bg-surface p-6 rounded-2xl border border-border shadow-[var(--elevation-card)] flex flex-col md:flex-row items-start md:items-center justify-between gap-4"
    >
      <div>
        <div class="flex items-center gap-2">
          <h1 class="text-xl sm:text-2xl font-extrabold text-text-primary tracking-tight">
            Thời khóa biểu tự học
          </h1>
          <Badge variant="lavender" class="hidden sm:inline-flex">
            EduSense
          </Badge>
        </div>
        <p class="text-xs sm:text-sm text-text-secondary mt-1 font-medium">
          Theo dõi lịch học, hạn nộp bài tập, lịch kiểm tra và chặng ôn tập AI trên EduSense.
        </p>
      </div>

      <!-- View mode toggle -->
      <div class="flex flex-wrap items-center gap-2.5 w-full md:w-auto">
        <div class="inline-flex items-center p-1 rounded-xl bg-surface-container border border-border">
          <button
            type="button"
            :class="[
              'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer',
              viewMode === 'table'
                ? 'bg-surface text-primary-text shadow-2xs'
                : 'text-text-secondary hover:text-text-primary',
            ]"
            @click="viewMode = 'table'"
          >
            <TableIcon class="w-3.5 h-3.5" />
            <span>Dạng bảng</span>
          </button>
          <button
            type="button"
            :class="[
              'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer',
              viewMode === 'list'
                ? 'bg-surface text-primary-text shadow-2xs'
                : 'text-text-secondary hover:text-text-primary',
            ]"
            @click="viewMode = 'list'"
          >
            <ListIcon class="w-3.5 h-3.5" />
            <span>Dạng danh sách</span>
          </button>
        </div>
      </div>
    </div>

    <!-- Week Navigator & Category Filters (Đủ 4 event_type) -->
    <div
      class="flex flex-col lg:flex-row items-start lg:items-center justify-between gap-4 bg-surface p-4 rounded-2xl border border-border shadow-[var(--elevation-card)]"
    >
      <!-- Week switcher & Date picker -->
      <div class="flex flex-wrap items-center gap-2.5">
        <div class="flex items-center gap-1">
          <button
            type="button"
            aria-label="Tuần trước"
            title="Tuần trước"
            class="p-1.5 rounded-xl border border-border hover:bg-surface-container text-text-primary transition-colors cursor-pointer"
            @click="selectedDate = addDays(selectedDate, -7)"
          >
            <ChevronLeft class="w-4 h-4" />
          </button>
          <button
            type="button"
            :disabled="isCurrentWeek"
            title="Quay về tuần hiện tại"
            class="px-2.5 py-1.5 rounded-xl border border-border hover:bg-surface-container text-xs font-bold text-text-primary transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-default"
            @click="selectedDate = new Date()"
          >
            Hôm nay
          </button>
          <button
            type="button"
            aria-label="Tuần sau"
            title="Tuần sau"
            class="p-1.5 rounded-xl border border-border hover:bg-surface-container text-text-primary transition-colors cursor-pointer"
            @click="selectedDate = addDays(selectedDate, 7)"
          >
            <ChevronRight class="w-4 h-4" />
          </button>
        </div>

        <label
          class="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-border bg-surface-container-low hover:bg-surface-container text-xs font-semibold text-text-primary cursor-pointer"
        >
          <CalendarIcon class="w-3.5 h-3.5 text-primary-text shrink-0" aria-hidden="true" />
          <input
            type="date"
            aria-label="Chọn ngày xem thời khóa biểu"
            :value="selectedDateKey"
            class="bg-transparent text-xs font-semibold text-text-primary focus:outline-none cursor-pointer"
            @change="handleDateInputChange"
          />
        </label>

        <div class="flex items-center gap-2">
          <span class="font-bold text-sm text-text-primary">
            {{ formatWeekRangeLabel(weekStart) }}
          </span>
          <span
            v-if="isCurrentWeek"
            class="text-xs px-2 py-0.5 rounded-md bg-primary-container text-primary-text font-semibold"
          >
            Hiện tại
          </span>
        </div>
      </div>

      <!-- 4 event_type Filter buttons -->
      <div class="flex items-center gap-1.5 overflow-x-auto w-full sm:w-auto pb-1 sm:pb-0">
        <button
          type="button"
          :class="[
            'px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap transition-colors cursor-pointer',
            filterType === 'all'
              ? 'bg-primary text-on-primary shadow-2xs'
              : 'bg-surface-container text-text-primary hover:bg-surface-container-high',
          ]"
          @click="filterType = 'all'"
        >
          Tất cả ({{ allEvents.length }})
        </button>
        <button
          type="button"
          :class="[
            'px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap transition-colors cursor-pointer',
            filterType === 'exam'
              ? 'bg-primary text-on-primary shadow-2xs'
              : 'bg-surface-container text-text-primary hover:bg-surface-container-high',
          ]"
          @click="filterType = 'exam'"
        >
          Lịch thi
        </button>
        <button
          type="button"
          :class="[
            'px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap transition-colors cursor-pointer',
            filterType === 'study_plan_item'
              ? 'bg-primary text-on-primary shadow-2xs'
              : 'bg-surface-container text-text-primary hover:bg-surface-container-high',
          ]"
          @click="filterType = 'study_plan_item'"
        >
          Chặng ôn tập
        </button>
      </div>
    </div>

    <!-- Loading Skeleton -->
    <div
      v-if="isLoading"
      class="bg-surface rounded-2xl border border-border p-8 space-y-4 animate-pulse"
    >
      <div class="h-6 w-48 bg-surface-container-high rounded-md" />
      <div class="h-64 bg-surface-container-high rounded-xl" />
    </div>

    <!-- Error State -->
    <div
      v-if="!isLoading && isError"
      class="bg-surface rounded-2xl p-8 border border-error-border text-center space-y-3"
    >
      <AlertCircle class="w-8 h-8 text-error mx-auto" />
      <h2 class="text-base font-bold text-text-primary">Lỗi tải thời khóa biểu</h2>
      <p class="text-xs text-text-secondary">
        {{ (error as Error)?.message || 'Không thể lấy dữ liệu lịch từ máy chủ.' }}
      </p>
      <Button variant="outline" size="sm" @click="refetch()">
        <template #leftIcon>
          <RotateCw class="w-3.5 h-3.5" />
        </template>
        Thử lại
      </Button>
    </div>

    <!-- Main View: DẠNG BẢNG THỜI KHÓA BIỂU -->
    <div
      v-if="!isLoading && !isError && viewMode === 'table'"
      class="bg-surface rounded-2xl border border-border shadow-[var(--elevation-card)] overflow-hidden"
    >
      <div class="overflow-x-auto">
        <table class="w-full min-w-[780px] lg:min-w-0 table-fixed border-collapse text-left">
          <thead>
            <tr class="bg-surface-container-low border-b border-border">
              <th
                class="w-28 py-3.5 px-3 text-xs font-bold text-text-secondary uppercase tracking-wider border-r border-border"
              >
                Khung giờ / Ca
              </th>
              <th
                v-for="day in weekDays"
                :key="day.dateKey"
                :class="[
                  'py-3.5 px-2 text-center border-r border-border last:border-r-0',
                  day.isToday
                    ? 'bg-primary-container/70 text-primary-text'
                    : !day.isToday && day.dateKey === selectedDateKey
                      ? 'bg-primary-container/40 text-primary-text'
                      : 'text-text-primary',
                ]"
              >
                <div class="font-extrabold text-sm truncate">{{ day.dayName }}</div>
                <div class="text-[11px] font-medium text-text-secondary mt-0.5 tabular-nums">
                  {{ day.dateStr }}
                </div>
                <span
                  v-if="day.isToday"
                  class="inline-block mt-1 px-1.5 py-0.2 rounded text-[10px] font-bold bg-primary text-on-primary"
                >
                  Hôm nay
                </span>
              </th>
            </tr>
          </thead>

          <tbody class="divide-y divide-border">
            <tr
              v-for="slot in TIME_SLOTS"
              :key="slot.id"
              class="hover:bg-surface-container-low/60 transition-colors"
            >
              <td class="py-4 px-2.5 bg-surface-container-low/70 border-r border-border align-top">
                <div class="font-bold text-xs text-text-primary">{{ slot.label }}</div>
                <div
                  class="text-[11px] font-semibold text-primary-text flex items-center gap-1 mt-1 tabular-nums"
                >
                  <Clock class="w-3 h-3 shrink-0" />
                  <span>{{ slot.startTime }} - {{ slot.endTime }}</span>
                </div>
                <span
                  class="inline-block mt-1 text-[10px] px-1.5 py-0.5 rounded bg-surface-container-high text-text-secondary font-medium"
                >
                  Ca {{ slot.period }}
                </span>
              </td>

              <td
                v-for="day in weekDays"
                :key="day.dateKey"
                :class="[
                  'p-2 border-r border-border last:border-r-0 align-top min-h-[112px]',
                  day.isToday
                    ? 'bg-primary-container/20'
                    : day.dateKey === selectedDateKey
                      ? 'bg-primary-container/12'
                      : '',
                ]"
              >
                <div
                  v-if="getEventsInCell(day.dateKey, slot.id).length === 0"
                  class="h-24 w-full flex items-center justify-center text-text-muted/60"
                >
                  <span class="text-xs">-</span>
                </div>
                <div v-else class="flex flex-col gap-2">
                  <div
                    v-for="ev in getEventsInCell(day.dateKey, slot.id)"
                    :key="ev.id"
                    :style="{
                      borderLeftColor: getEventColor(ev),
                      borderLeftWidth: '4px',
                    }"
                    :class="[
                      'group relative p-2 rounded-xl border text-left cursor-pointer transition-all duration-150 hover:shadow-md hover:-translate-y-0.5 min-w-0',
                      ev.event_type === 'exam'
                        ? 'bg-error-container border-error-border hover:border-error'
                        : ev.event_type === 'study_plan_item'
                          ? 'bg-primary-container/80 border-primary-border hover:border-primary'
                          : 'bg-tertiary-container border-primary-border hover:border-primary',
                    ]"
                    @click="selectedEvent = ev"
                  >
                    <div class="flex items-center justify-between gap-1 mb-1">
                      <span
                        class="text-[10px] font-bold px-1.5 py-0.2 rounded truncate max-w-[75%]"
                        :class="
                          ev.event_type === 'study_plan_item'
                            ? 'bg-primary-container text-on-primary-container border border-primary-border'
                            : !ev.color
                              ? ev.event_type === 'exam'
                                ? 'bg-error text-on-error'
                                : 'bg-primary text-on-primary'
                              : ''
                        "
                        :style="
                          ev.event_type !== 'study_plan_item' && ev.color
                            ? { backgroundColor: ev.color, color: '#FFFFFF' }
                            : undefined
                        "
                      >
                        {{
                          ev.event_type === 'study_plan_item'
                            ? 'CHẶNG ÔN'
                            : ev.course_code || 'CHUNG'
                        }}
                      </span>

                      <GraduationCap
                        v-if="ev.event_type === 'exam'"
                        class="w-3.5 h-3.5 text-error shrink-0"
                      />
                      <Sparkles
                        v-else-if="ev.event_type === 'study_plan_item'"
                        class="w-3.5 h-3.5 text-primary-text shrink-0"
                      />
                      <BookOpen v-else class="w-3.5 h-3.5 text-primary-text shrink-0" />
                    </div>

                    <h4
                      class="font-bold text-xs text-text-primary leading-snug line-clamp-3 break-words group-hover:text-primary-text"
                    >
                      {{ ev.title }}
                    </h4>

                    <div class="flex items-center gap-1 text-[11px] text-text-secondary mt-1.5">
                      <Clock class="w-3 h-3 shrink-0 text-text-muted" />
                      <span class="tabular-nums">{{ formatTimeVN(ev.start_time) }}</span>
                    </div>
                  </div>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- Table Footer: Legend -->
      <div
        class="p-4 bg-surface-container-low border-t border-border flex flex-wrap items-center justify-between gap-3 text-xs text-text-secondary"
      >
        <div class="flex flex-wrap items-center gap-4">
          <span class="font-semibold text-text-primary">Chú thích màu:</span>
          <div class="flex items-center gap-1.5">
            <span class="w-3 h-3 rounded-md bg-error" />
            <span>Lịch kiểm tra</span>
          </div>
          <div class="flex items-center gap-1.5">
            <span class="w-3 h-3 rounded-md bg-primary-container border border-primary-border" />
            <span>Chặng ôn tập AI</span>
          </div>
        </div>
        <div class="text-[11px] text-text-muted">
          * Bấm vào từng ô để xem chi tiết.
        </div>
      </div>
    </div>

    <!-- Alternate View: DẠNG DANH SÁCH -->
    <div v-if="!isLoading && !isError && viewMode === 'list'" class="space-y-3">
      <Card
        v-for="ev in filteredEvents"
        :key="ev.id"
        hoverable
        class="flex items-center justify-between gap-4 cursor-pointer"
        @click="selectedEvent = ev"
      >
        <div class="flex items-start gap-4">
          <div class="shrink-0 mt-1">
            <GraduationCap
              v-if="ev.event_type === 'exam'"
              class="w-7 h-7 text-error"
              :stroke-width="2.2"
            />
            <Sparkles
              v-else-if="ev.event_type === 'study_plan_item'"
              class="w-7 h-7 text-primary-text"
              :stroke-width="2.2"
            />
            <BookOpen v-else class="w-7 h-7 text-primary-text" :stroke-width="2.2" />
          </div>

          <div>
            <div class="flex items-center gap-2 mb-1">
              <Badge variant="neutral">{{ ev.course_code || 'Chung' }}</Badge>
              <span class="text-xs text-text-muted">{{ formatDateVN(ev.start_time) }}</span>
            </div>
            <h2 class="text-sm sm:text-base font-semibold text-text-primary">{{ ev.title }}</h2>
            <p
              v-if="formatShortEventDescription(ev.description)"
              class="mt-1 text-xs text-text-secondary line-clamp-2"
            >
              {{ formatShortEventDescription(ev.description) }}
            </p>
          </div>
        </div>

        <Badge :variant="getEventTypeBadgeMeta(ev.event_type).variant">
          {{ getEventTypeBadgeMeta(ev.event_type).label }}
        </Badge>
      </Card>
    </div>

    <!-- Empty State -->
    <Card
      v-if="!isLoading && !isError && filteredEvents.length === 0"
      class="p-10 text-center space-y-3"
    >
      <BookOpen class="w-10 h-10 text-primary-text mx-auto" />
      <h2 class="text-sm font-bold text-text-primary">Không có sự kiện nào</h2>
      <p class="text-xs text-text-secondary">
        Không tìm thấy sự kiện nào thỏa mãn bộ lọc hiện tại.
      </p>
      <Button variant="outline" size="sm" @click="filterType = 'all'">
        Xem tất cả sự kiện
      </Button>
    </Card>

    <!-- Modal chi tiết sự kiện -->
    <Teleport to="body">
      <div
        v-if="selectedEvent"
        class="fixed inset-0 z-50 flex items-center justify-center bg-[var(--scrim)] backdrop-blur-xs p-4"
        @click="selectedEvent = null"
      >
        <div
          class="bg-surface rounded-3xl p-6 max-w-md w-full max-h-[85vh] overflow-y-auto border border-border shadow-[var(--elevation-modal)] space-y-4"
          @click.stop
        >
          <div class="flex items-start justify-between gap-3">
            <div>
              <div class="mb-1.5">
                <Badge :variant="getEventTypeBadgeMeta(selectedEvent.event_type).variant">
                  {{ getEventTypeBadgeMeta(selectedEvent.event_type).label }}
                </Badge>
              </div>
              <h3 class="text-lg font-bold text-text-primary leading-snug">
                {{ selectedEvent.title }}
              </h3>
            </div>
            <button
              type="button"
              class="p-1 rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-container cursor-pointer"
              @click="selectedEvent = null"
            >
              ✕
            </button>
          </div>

          <div
            class="space-y-2.5 text-xs text-text-secondary bg-surface-container-low p-3.5 rounded-xl border border-border"
          >
            <div class="flex items-center gap-2">
              <Clock class="w-4 h-4 text-primary-text shrink-0" />
              <span>
                Thời gian: {{ formatTimeVN(selectedEvent.start_time)
                }}{{
                  selectedEvent.end_time ? ` - ${formatTimeVN(selectedEvent.end_time)}` : ''
                }}
                ({{ formatDateVN(selectedEvent.start_time) }})
              </span>
            </div>
            <div
              v-if="formatShortEventDescription(selectedEvent.description)"
              class="flex items-start gap-2 pt-1.5 border-t border-border"
            >
              <Info class="w-4 h-4 text-primary-text shrink-0 mt-0.5" />
              <span class="leading-relaxed">
                {{ formatShortEventDescription(selectedEvent.description) }}
              </span>
            </div>
          </div>

          <div class="flex justify-end gap-2 pt-2">
            <Button variant="outline" size="sm" @click="selectedEvent = null">
              Đóng
            </Button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
