import type {
  MarkAllReadData,
  NotificationActionResponse,
  NotificationData,
  NotificationListData,
  NotificationListQueryParams,
  UnreadCountData,
} from '../types';
import { requestData, requestEnvelope } from './httpClient';

export async function listNotifications(
  params?: NotificationListQueryParams
): Promise<NotificationListData> {
  return requestData<NotificationListData>('/api/v1/notifications', {
    method: 'GET',
    query: {
      is_read: params?.is_read,
      category: params?.category,
      skip: params?.skip ?? 0,
      limit: params?.limit ?? 50,
    },
  });
}

export async function getUnreadCount(): Promise<UnreadCountData> {
  return requestData<UnreadCountData>('/api/v1/notifications/unread-count', {
    method: 'GET',
  });
}

export async function markAllNotificationsAsRead(): Promise<MarkAllReadData> {
  return requestData<MarkAllReadData>('/api/v1/notifications/mark-all-read', {
    method: 'POST',
  });
}

export async function markNotificationAsRead(id: string): Promise<NotificationData> {
  return requestData<NotificationData>(`/api/v1/notifications/${id}/read`, {
    method: 'PATCH',
  });
}

export async function deleteNotification(id: string): Promise<NotificationActionResponse> {
  return requestEnvelope<NotificationActionResponse>(`/api/v1/notifications/${id}`, {
    method: 'DELETE',
  });
}
