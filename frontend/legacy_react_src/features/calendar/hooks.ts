import { useQuery } from '@tanstack/react-query';
import * as calendarApi from '../../api/calendar';
import type { CalendarData, CalendarQueryParams } from '../../types';

export function useCalendarEvents(params?: CalendarQueryParams) {
  return useQuery<CalendarData>({
    queryKey: ['calendar', params],
    queryFn: () => calendarApi.getCalendar(params),
    staleTime: 60 * 1000,
  });
}
