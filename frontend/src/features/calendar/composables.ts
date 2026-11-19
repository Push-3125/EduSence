import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useQuery } from '@tanstack/vue-query';
import * as calendarApi from '../../api/calendar';
import type { CalendarData, CalendarQueryParams } from '../../types';

export function useCalendarEvents(
  params?: MaybeRefOrGetter<CalendarQueryParams | undefined>
) {
  return useQuery<CalendarData>({
    queryKey: computed(() => ['calendar', toValue(params)]),
    queryFn: () => calendarApi.getCalendar(toValue(params)),
    staleTime: 60 * 1000,
  });
}
