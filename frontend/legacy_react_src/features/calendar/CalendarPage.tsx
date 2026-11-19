import React, { useState, useEffect } from 'react';
import {
  Clock,
  MapPin,
  ChevronLeft,
  ChevronRight,
  BookOpen,
  AlertCircle,
  GraduationCap,
  Sparkles,
  Table as TableIcon,
  List as ListIcon,
  Info,
  RotateCw,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { useUIStore } from '../../stores/ui';
import { useCalendarEvents } from './hooks';
import type { CalendarEventResponse } from '../../types';

interface TimeSlot {
  id: string;
  label: string;
  period: string;
  startTime: string;
  endTime: string;
}

const TIME_SLOTS: TimeSlot[] = [
  { id: 'morning_1', label: 'Tiết 1 - 2', period: 'Sáng', startTime: '07:30', endTime: '09:30' },
  { id: 'morning_2', label: 'Tiết 3 - 4', period: 'Sáng', startTime: '09:45', endTime: '11:45' },
  { id: 'afternoon_1', label: 'Tiết 5 - 6', period: 'Chiều', startTime: '13:30', endTime: '15:30' },
  { id: 'afternoon_2', label: 'Tiết 7 - 8', period: 'Chiều', startTime: '15:45', endTime: '17:45' },
  { id: 'evening', label: 'Tối', period: 'Tối', startTime: '18:00', endTime: '20:30' },
];

interface DayColumn {
  dayOfWeek: number; // 1 = Thứ 2, ..., 6 = Thứ 7, 0 = Chủ nhật
  dayName: string;
  dateStr: string; // dd/MM
  isToday?: boolean;
}

const WEEK_DAYS: DayColumn[] = [
  { dayOfWeek: 1, dayName: 'Thứ Hai', dateStr: '09/11' },
  { dayOfWeek: 2, dayName: 'Thứ Ba', dateStr: '10/11' },
  { dayOfWeek: 3, dayName: 'Thứ Tư', dateStr: '11/11' },
  { dayOfWeek: 4, dayName: 'Thứ Năm', dateStr: '12/11' },
  { dayOfWeek: 5, dayName: 'Thứ Sáu', dateStr: '13/11' },
  { dayOfWeek: 6, dayName: 'Thứ Bảy', dateStr: '14/11' },
  { dayOfWeek: 0, dayName: 'Chủ Nhật', dateStr: '15/11', isToday: true },
];

// Helper lấy màu hiển thị ưu tiên color từ API; nếu null mới dùng màu mặc định theo loại
export function getEventColor(ev: CalendarEventResponse): string {
  if (ev.color) return ev.color;
  switch (ev.event_type) {
    case 'class_session':
      return '#7C3AED';
    case 'assignment':
      return '#F59E0B';
    case 'exam':
      return '#EF4444';
    case 'study_plan_item':
      return '#EDE9FE';
    default:
      return '#7C3AED';
  }
}

export const CalendarPage: React.FC = () => {
  const addToast = useUIStore((state) => state.addToast);
  const [viewMode, setViewMode] = useState<'table' | 'list'>('table');
  const [filterType, setFilterType] = useState<
    'all' | 'class_session' | 'assignment' | 'exam' | 'study_plan_item'
  >('all');
  const [selectedEvent, setSelectedEvent] = useState<CalendarEventResponse | null>(null);

  const {
    data: calendarData,
    isLoading,
    isError,
    error,
    refetch,
  } = useCalendarEvents();

  useEffect(() => {
    if (isError) {
      addToast({
        title: 'Lỗi tải thời khóa biểu',
        description: (error as Error)?.message || 'Vui lòng kiểm tra lại kết nối.',
        variant: 'error',
      });
    }
  }, [isError, error, addToast]);

  const allEvents = calendarData?.events ?? [];

  // Lọc theo loại sự kiện (hỗ trợ đủ 4 event_type)
  const filteredEvents = allEvents.filter((ev) => {
    if (filterType === 'all') return true;
    return ev.event_type === filterType;
  });

  // Helper tìm sự kiện theo thứ và khung giờ
  const getEventsForSlotAndDay = (dayOfWeek: number, slot: TimeSlot) => {
    return filteredEvents.filter((ev) => {
      const evDate = new Date(ev.start_time);
      const evDay = evDate.getDay();
      if (evDay !== dayOfWeek) return false;

      const evHours = evDate.getUTCHours().toString().padStart(2, '0');
      const evMinutes = evDate.getUTCMinutes().toString().padStart(2, '0');
      const evTime = `${evHours}:${evMinutes}`;

      const [slotStartH] = slot.startTime.split(':').map(Number);
      const [slotEndH] = slot.endTime.split(':').map(Number);
      const [evH] = evTime.split(':').map(Number);

      return evH >= slotStartH && evH < slotEndH;
    });
  };

  const getEventTypeBadge = (type: string) => {
    switch (type) {
      case 'class_session':
        return <Badge variant="lavender">Lớp học</Badge>;
      case 'assignment':
        return <Badge variant="warning">Hạn bài tập</Badge>;
      case 'exam':
        return <Badge variant="danger">Lịch thi</Badge>;
      case 'study_plan_item':
        return <Badge variant="primary">Chặng ôn tập</Badge>;
      default:
        return <Badge variant="neutral">{type}</Badge>;
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Header Card */}
      <div className="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
              Thời khóa biểu tự học trực tuyến
            </h1>
            <Badge variant="lavender" className="hidden sm:inline-flex">
              Lịch học Online • 2026-2027
            </Badge>
          </div>
          <p className="text-xs sm:text-sm text-[#64748B] mt-1 font-medium">
            Theo dõi chi tiết lịch học trực tuyến, hạn nộp bài tập, lịch kiểm tra online và chặng ôn tập AI dạng bảng trực quan.
          </p>
        </div>

        {/* View mode toggle */}
        <div className="flex flex-wrap items-center gap-2.5 w-full md:w-auto">
          <div className="inline-flex items-center p-1 rounded-xl bg-[#F3F4F6] border border-[#E5E7EB]">
            <button
              type="button"
              onClick={() => setViewMode('table')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                viewMode === 'table'
                  ? 'bg-white text-[#7C3AED] shadow-2xs'
                  : 'text-[#64748B] hover:text-[#334155]'
              }`}
            >
              <TableIcon className="w-3.5 h-3.5" />
              <span>Dạng bảng</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode('list')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                viewMode === 'list'
                  ? 'bg-white text-[#7C3AED] shadow-2xs'
                  : 'text-[#64748B] hover:text-[#334155]'
              }`}
            >
              <ListIcon className="w-3.5 h-3.5" />
              <span>Dạng danh sách</span>
            </button>
          </div>
        </div>
      </div>

      {/* Week Navigator & Category Filters (Đủ 4 event_type) */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white p-4 rounded-2xl border border-[#E5E7EB] shadow-2xs">
        {/* Week switcher */}
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1">
            <button
              type="button"
              className="p-1.5 rounded-xl border border-[#E5E7EB] hover:bg-[#F3F4F6] text-[#334155] transition-colors cursor-pointer"
              title="Tuần trước"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              type="button"
              className="p-1.5 rounded-xl border border-[#E5E7EB] hover:bg-[#F3F4F6] text-[#334155] transition-colors cursor-pointer"
              title="Tuần sau"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
          <div className="flex items-center gap-2">
            <span className="font-bold text-sm text-[#334155]">Tuần 10 (09/11/2026 - 15/11/2026)</span>
            <span className="text-xs px-2 py-0.5 rounded-md bg-[#EDE9FE] text-[#7C3AED] font-semibold">
              Hiện tại
            </span>
          </div>
        </div>

        {/* 4 event_type Filter buttons */}
        <div className="flex items-center gap-1.5 overflow-x-auto w-full sm:w-auto pb-1 sm:pb-0">
          <button
            type="button"
            onClick={() => setFilterType('all')}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap transition-colors cursor-pointer ${
              filterType === 'all'
                ? 'bg-[#7C3AED] text-white shadow-2xs'
                : 'bg-[#F3F4F6] text-[#334155] hover:bg-[#E5E7EB]'
            }`}
          >
            Tất cả ({allEvents.length})
          </button>
          <button
            type="button"
            onClick={() => setFilterType('class_session')}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap transition-colors cursor-pointer ${
              filterType === 'class_session'
                ? 'bg-[#7C3AED] text-white shadow-2xs'
                : 'bg-[#F3F4F6] text-[#334155] hover:bg-[#E5E7EB]'
            }`}
          >
            Lớp học
          </button>
          <button
            type="button"
            onClick={() => setFilterType('assignment')}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap transition-colors cursor-pointer ${
              filterType === 'assignment'
                ? 'bg-[#7C3AED] text-white shadow-2xs'
                : 'bg-[#F3F4F6] text-[#334155] hover:bg-[#E5E7EB]'
            }`}
          >
            Bài tập & Hạn
          </button>
          <button
            type="button"
            onClick={() => setFilterType('exam')}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap transition-colors cursor-pointer ${
              filterType === 'exam'
                ? 'bg-[#7C3AED] text-white shadow-2xs'
                : 'bg-[#F3F4F6] text-[#334155] hover:bg-[#E5E7EB]'
            }`}
          >
            Lịch thi
          </button>
          <button
            type="button"
            onClick={() => setFilterType('study_plan_item')}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap transition-colors cursor-pointer ${
              filterType === 'study_plan_item'
                ? 'bg-[#7C3AED] text-white shadow-2xs'
                : 'bg-[#F3F4F6] text-[#334155] hover:bg-[#E5E7EB]'
            }`}
          >
            Chặng ôn tập
          </button>
        </div>
      </div>

      {/* Loading Skeleton */}
      {isLoading && (
        <div className="bg-white rounded-2xl border border-[#E5E7EB] p-8 space-y-4 animate-pulse">
          <div className="h-6 w-48 bg-slate-200 rounded-md" />
          <div className="h-64 bg-slate-200 rounded-xl" />
        </div>
      )}

      {/* Error State */}
      {!isLoading && isError && (
        <div className="bg-white rounded-2xl p-8 border border-red-200 text-center space-y-3">
          <AlertCircle className="w-8 h-8 text-red-500 mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">Lỗi tải thời khóa biểu</h2>
          <p className="text-xs text-[#64748B]">
            {(error as Error)?.message || 'Không thể lấy dữ liệu lịch từ máy chủ.'}
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => refetch()}
            leftIcon={<RotateCw className="w-3.5 h-3.5" />}
          >
            Thử lại
          </Button>
        </div>
      )}

      {/* Main View: DẠNG BẢNG THỜI KHÓA BIỂU */}
      {!isLoading && !isError && viewMode === 'table' && (
        <div className="bg-white rounded-2xl border border-[#E5E7EB] shadow-2xs overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] border-collapse text-left">
              <thead>
                <tr className="bg-[#F3F4F6] border-b border-[#E5E7EB]">
                  <th className="w-36 py-3.5 px-4 text-xs font-bold text-[#64748B] uppercase tracking-wider border-r border-[#E5E7EB]">
                    Khung giờ / Ca
                  </th>
                  {WEEK_DAYS.map((day) => (
                    <th
                      key={day.dayOfWeek}
                      className={`py-3.5 px-3 text-center border-r border-[#E5E7EB] last:border-r-0 ${
                        day.isToday ? 'bg-[#EDE9FE]/50 text-[#7C3AED]' : 'text-[#334155]'
                      }`}
                    >
                      <div className="font-extrabold text-sm">{day.dayName}</div>
                      <div className="text-[11px] font-medium text-[#64748B] mt-0.5">{day.dateStr}</div>
                      {day.isToday && (
                        <span className="inline-block mt-1 px-1.5 py-0.2 rounded text-[10px] font-bold bg-[#7C3AED] text-white">
                          Hôm nay
                        </span>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>

              <tbody className="divide-y divide-[#E5E7EB]">
                {TIME_SLOTS.map((slot) => (
                  <tr key={slot.id} className="hover:bg-slate-50/50 transition-colors">
                    <td className="py-4 px-3 bg-[#F8FAFC]/60 border-r border-[#E5E7EB] align-top">
                      <div className="font-bold text-xs text-[#334155]">{slot.label}</div>
                      <div className="text-[11px] font-semibold text-[#7C3AED] flex items-center gap-1 mt-1">
                        <Clock className="w-3 h-3" />
                        <span>{slot.startTime} - {slot.endTime}</span>
                      </div>
                      <span className="inline-block mt-1 text-[10px] px-1.5 py-0.5 rounded bg-[#E5E7EB] text-[#64748B] font-medium">
                        Ca {slot.period}
                      </span>
                    </td>

                    {WEEK_DAYS.map((day) => {
                      const eventsInCell = getEventsForSlotAndDay(day.dayOfWeek, slot);

                      return (
                        <td
                          key={day.dayOfWeek}
                          className={`p-2.5 border-r border-[#E5E7EB] last:border-r-0 align-top h-28 ${
                            day.isToday ? 'bg-[#EDE9FE]/10' : ''
                          }`}
                        >
                          {eventsInCell.length === 0 ? (
                            <div className="h-full w-full flex items-center justify-center text-slate-300">
                              <span className="text-xs">-</span>
                            </div>
                          ) : (
                            <div className="space-y-2">
                              {eventsInCell.map((ev) => {
                                const isExam = ev.event_type === 'exam';
                                const isAssignment = ev.event_type === 'assignment';
                                const isStudyPlan = ev.event_type === 'study_plan_item';
                                const customColor = getEventColor(ev);

                                return (
                                  <div
                                    key={ev.id}
                                    onClick={() => setSelectedEvent(ev)}
                                    style={{
                                      borderLeftColor: customColor,
                                      borderLeftWidth: '4px',
                                    }}
                                    className={`group relative p-2.5 rounded-xl border text-left cursor-pointer transition-all duration-150 hover:shadow-md hover:-translate-y-0.5 ${
                                      isExam
                                        ? 'bg-red-50/80 border-red-200 hover:border-red-400'
                                        : isAssignment
                                        ? 'bg-amber-50/80 border-amber-200 hover:border-amber-400'
                                        : isStudyPlan
                                        ? 'bg-[#EDE9FE]/60 border-[#DDD6FE] hover:border-[#7C3AED]'
                                        : 'bg-purple-50/60 border-purple-200 hover:border-[#7C3AED]'
                                    }`}
                                  >
                                    <div className="flex items-center justify-between gap-1 mb-1">
                                      <span
                                        className="text-[10px] font-bold px-1.5 py-0.2 rounded"
                                        style={{
                                          backgroundColor: isStudyPlan ? '#EDE9FE' : customColor,
                                          color: isStudyPlan ? '#6D28D9' : '#FFFFFF',
                                        }}
                                      >
                                        {isStudyPlan ? 'CHẶNG ÔN' : ev.course_code || 'CHUNG'}
                                      </span>

                                      {isExam && (
                                        <GraduationCap className="w-3.5 h-3.5 text-red-600" />
                                      )}
                                      {isAssignment && (
                                        <AlertCircle className="w-3.5 h-3.5 text-amber-600" />
                                      )}
                                      {isStudyPlan && (
                                        <Sparkles className="w-3.5 h-3.5 text-[#7C3AED]" />
                                      )}
                                      {!isExam && !isAssignment && !isStudyPlan && (
                                        <BookOpen className="w-3.5 h-3.5 text-[#7C3AED]" />
                                      )}
                                    </div>

                                    <h4 className="font-bold text-xs text-[#334155] leading-snug line-clamp-2 group-hover:text-[#7C3AED]">
                                      {ev.title}
                                    </h4>

                                    {ev.location && (
                                      <div className="flex items-center gap-1 text-[11px] text-[#64748B] mt-1.5 truncate">
                                        <MapPin className="w-3 h-3 shrink-0 text-[#94A3B8]" />
                                        <span className="truncate">{ev.location}</span>
                                      </div>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Table Footer: Legend (Hỗ trợ đủ 4 event_type) */}
          <div className="p-4 bg-[#F8FAFC] border-t border-[#E5E7EB] flex flex-wrap items-center justify-between gap-3 text-xs text-[#64748B]">
            <div className="flex flex-wrap items-center gap-4">
              <span className="font-semibold text-[#334155]">Chú thích màu:</span>
              <div className="flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-md bg-[#7C3AED]" />
                <span>Phiên học trực tuyến</span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-md bg-[#F59E0B]" />
                <span>Hạn bài tập</span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-md bg-[#EF4444]" />
                <span>Lịch kiểm tra online</span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-md bg-[#EDE9FE] border border-[#DDD6FE]" />
                <span>Chặng ôn tập AI</span>
              </div>
            </div>
            <div className="text-[11px] text-[#94A3B8]">
              * Bấm vào từng ô để xem chi tiết phiên học & kênh trực tuyến.
            </div>
          </div>
        </div>
      )}

      {/* Alternate View: DẠNG DANH SÁCH */}
      {!isLoading && !isError && viewMode === 'list' && (
        <div className="space-y-3">
          {filteredEvents.map((ev) => {
            const isExam = ev.event_type === 'exam';
            const isAssignment = ev.event_type === 'assignment';
            const isStudyPlan = ev.event_type === 'study_plan_item';

            return (
              <Card
                key={ev.id}
                hoverable
                onClick={() => setSelectedEvent(ev)}
                className="flex items-center justify-between gap-4 cursor-pointer"
              >
                <div className="flex items-start gap-4">
                  <div className="shrink-0 mt-1">
                    {isExam ? (
                      <GraduationCap className="w-7 h-7 text-red-600" strokeWidth={2.2} />
                    ) : isAssignment ? (
                      <AlertCircle className="w-7 h-7 text-amber-600" strokeWidth={2.2} />
                    ) : isStudyPlan ? (
                      <Sparkles className="w-7 h-7 text-[#7C3AED]" strokeWidth={2.2} />
                    ) : (
                      <BookOpen className="w-7 h-7 text-[#7C3AED]" strokeWidth={2.2} />
                    )}
                  </div>

                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <Badge variant="neutral">{ev.course_code || 'Chung'}</Badge>
                      <span className="text-xs text-[#94A3B8]">
                        {new Date(ev.start_time).toLocaleDateString('vi-VN')}
                      </span>
                    </div>
                    <h2 className="text-sm sm:text-base font-semibold text-[#334155]">{ev.title}</h2>
                    <div className="flex items-center gap-3 mt-1 text-xs text-[#94A3B8]">
                      {ev.location && (
                        <span className="flex items-center gap-1">
                          <MapPin className="w-3.5 h-3.5" />
                          {ev.location}
                        </span>
                      )}
                      {ev.description && <span>{ev.description}</span>}
                    </div>
                  </div>
                </div>

                {getEventTypeBadge(ev.event_type)}
              </Card>
            );
          })}
        </div>
      )}

      {/* Empty State */}
      {!isLoading && !isError && filteredEvents.length === 0 && (
        <Card className="p-10 text-center space-y-3">
          <BookOpen className="w-10 h-10 text-[#6D28D9] mx-auto" />
          <h2 className="text-sm font-bold text-[#334155]">Không có sự kiện nào</h2>
          <p className="text-xs text-[#64748B]">
            Không tìm thấy sự kiện nào thỏa mãn bộ lọc hiện tại.
          </p>
          <Button variant="outline" size="sm" onClick={() => setFilterType('all')}>
            Xem tất cả sự kiện
          </Button>
        </Card>
      )}

      {/* Modal chi tiết sự kiện */}
      {selectedEvent && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="bg-white rounded-3xl p-6 max-w-md w-full border border-[#E5E7EB] shadow-xl space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="mb-1.5">
                  {getEventTypeBadge(selectedEvent.event_type)}
                </div>
                <h3 className="text-lg font-bold text-[#334155] leading-snug">
                  {selectedEvent.title}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedEvent(null)}
                className="p-1 rounded-lg text-[#94A3B8] hover:text-[#334155] hover:bg-[#F3F4F6] cursor-pointer"
              >
                ✕
              </button>
            </div>

            <div className="space-y-2.5 text-xs text-[#64748B] bg-[#F8FAFC] p-3.5 rounded-xl border border-[#E5E7EB]">
              <div className="flex items-center gap-2">
                <Clock className="w-4 h-4 text-[#7C3AED]" />
                <span>
                  Thời gian: {new Date(selectedEvent.start_time).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}
                  {selectedEvent.end_time ? ` - ${new Date(selectedEvent.end_time).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}` : ''} ({new Date(selectedEvent.start_time).toLocaleDateString('vi-VN')})
                </span>
              </div>
              {selectedEvent.location && (
                <div className="flex items-center gap-2">
                  <MapPin className="w-4 h-4 text-[#7C3AED]" />
                  <span>Hình thức / Kênh học: {selectedEvent.location}</span>
                </div>
              )}
              {selectedEvent.description && (
                <div className="flex items-start gap-2 pt-1 border-t border-[#E5E7EB]">
                  <Info className="w-4 h-4 text-[#7C3AED] shrink-0 mt-0.5" />
                  <span>{selectedEvent.description}</span>
                </div>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setSelectedEvent(null)}
              >
                Đóng
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
