import { useQuery } from '@tanstack/vue-query';
import * as progressApi from '../../api/progress';
import * as calendarApi from '../../api/calendar';
import * as subscriptionsApi from '../../api/subscriptions';
import type {
  CalendarData,
  DashboardProgressResponseData,
  SubscriptionData,
} from '../../types';

export function useDashboardProgress() {
  return useQuery<DashboardProgressResponseData>({
    queryKey: ['progress', 'dashboard'],
    queryFn: () => progressApi.getDashboard(),
    staleTime: 60 * 1000,
  });
}

export function useDashboardCalendar() {
  return useQuery<CalendarData>({
    queryKey: ['calendar', 'dashboard'],
    queryFn: () => calendarApi.getCalendar(),
    staleTime: 60 * 1000,
  });
}

export function useDashboardSubscription() {
  return useQuery<SubscriptionData>({
    queryKey: ['subscriptions', 'current'],
    queryFn: () => subscriptionsApi.getCurrentSubscription(),
    staleTime: 5 * 60 * 1000,
  });
}
