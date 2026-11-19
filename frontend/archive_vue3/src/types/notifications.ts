export interface NotificationData {
  id: string;
  user_id: string;
  notification_type: string;
  category: string;
  title: string;
  content: string;
  channel: string;
  target_url?: string | null;
  is_read: boolean;
  created_at: string;
}

export interface NotificationListData {
  items: NotificationData[];
  total: number;
  skip: number;
  limit: number;
}

export interface UnreadCountData {
  unread_count: number;
}

export interface MarkAllReadData {
  updated_count: number;
}

export interface NotificationActionResponse {
  success?: boolean;
  message: string;
}

export interface NotificationListQueryParams {
  is_read?: boolean | null;
  category?: string | null;
  skip?: number;
  limit?: number;
}

export interface NotificationResponse {
  success?: boolean;
  data: NotificationData;
  message?: string;
}

export interface NotificationListResponse {
  success?: boolean;
  data: NotificationListData;
  message?: string;
}

export interface UnreadCountResponse {
  success?: boolean;
  data: UnreadCountData;
  message?: string;
}

export interface MarkAllReadResponse {
  success?: boolean;
  data: MarkAllReadData;
  message?: string;
}
