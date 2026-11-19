export interface NotificationTargetInput {
  target_url?: string | null;
  category?: string | null;
  notification_type?: string | null;
  title?: string | null;
}

export function resolveNotificationTargetUrl(n: NotificationTargetInput): string {
  const raw = n.target_url?.trim();
  if (raw && raw.startsWith('/')) {
    return raw;
  }

  const category = (n.category || '').toLowerCase();
  const type = (n.notification_type || '').toLowerCase();
  const title = (n.title || '').toLowerCase();

  if (category === 'deadline' || type.includes('assignment') || title.includes('bài tập') || title.includes('deadline')) {
    return '/assignments';
  }
  if (category === 'exam' || type.includes('exam') || title.includes('kỳ thi') || title.includes('bài thi')) {
    return '/exams';
  }
  if (category === 'practice' || type.includes('practice') || title.includes('luyện đề') || title.includes('đề thi')) {
    return '/practice';
  }
  if (category === 'study_plan' || type.includes('plan') || title.includes('kế hoạch') || title.includes('nhiệm vụ')) {
    return '/study-plans';
  }
  if (category === 'document' || type.includes('document') || title.includes('tài liệu')) {
    return '/documents';
  }
  if (category === 'calendar' || type.includes('schedule') || title.includes('lịch học')) {
    return '/calendar';
  }
  if (category === 'subscription' || type.includes('payment') || title.includes('gói') || title.includes('thanh toán')) {
    return '/pricing';
  }
  if (category === 'course' || type.includes('course') || title.includes('môn học') || title.includes('khóa học')) {
    return '/courses';
  }

  return '/dashboard';
}
