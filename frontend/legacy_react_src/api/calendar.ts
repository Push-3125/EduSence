import type { CalendarData, CalendarQueryParams } from '../types';
import { requestData } from './httpClient';

export async function getCalendar(params?: CalendarQueryParams): Promise<CalendarData> {
  return requestData<CalendarData>('/api/v1/calendar', {
    method: 'GET',
    query: {
      from_date: params?.from_date,
      to_date: params?.to_date,
      course_id: params?.course_id,
      event_types: params?.event_types,
    },
  });
}
