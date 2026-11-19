export interface CalendarEventResponse {
  id: string;
  event_type: string;
  title: string;
  course_id?: string | null;
  course_name?: string | null;
  course_code?: string | null;
  start_time: string;
  end_time?: string | null;
  location?: string | null;
  status?: string | null;
  priority?: string | null;
  description?: string | null;
  color?: string | null;
  item_type?: string | null;
}

export interface CalendarData {
  from_date: string;
  to_date: string;
  total_events: number;
  events: CalendarEventResponse[];
}

export interface CalendarQueryParams {
  from_date?: string | null;
  to_date?: string | null;
  course_id?: string | null;
  event_types?: string | null;
}

export interface CalendarResponse {
  success?: boolean;
  data: CalendarData;
  message?: string;
}
