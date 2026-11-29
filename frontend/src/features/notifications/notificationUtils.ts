export interface NotificationTargetInput {
  target_url?: string | null;
  category?: string | null;
  notification_type?: string | null;
  title?: string | null;
}

export function resolveNotificationTargetUrl(n: NotificationTargetInput): string {
  const raw = n.target_url?.trim();
  if (raw && raw.startsWith('/')) {
    // Normalize known legacy/404 notification URLs so historical records never hit 404 (BS-08)
    if (/^\/exams\/[^/?#]+$/.test(raw)) {
      return '/exams';
    }
    if (raw === '/admin/payments' || raw.startsWith('/admin/payments/')) {
      return '/admin/stats';
    }
    if (raw === '/assignments' || raw.startsWith('/assignments/') || raw.startsWith('/assignments?')) {
      return '/courses';
    }
    return raw;
  }

  const category = (n.category || '').toLowerCase();
  const type = (n.notification_type || '').toLowerCase();
  const title = (n.title || '').toLowerCase();

  if (type === 'payment_review' || type === 'notebooklm_session_expired') {
    return '/admin/stats';
  }
  if (category === 'deadline' || category === 'assignments' || type.includes('assignment') || title.includes('deadline')) {
    return '/courses';
  }
  if (category === 'exam' || category === 'exams' || type.includes('exam') || title.includes('kỳ thi') || title.includes('bài thi')) {
    return '/exams';
  }
  if (category === 'practice' || type.includes('practice') || title.includes('luyện đề') || title.includes('đề thi') || title.includes('chấm')) {
    return '/practice';
  }
  if (category === 'study_plan' || category === 'study_plans' || type.includes('plan') || title.includes('kế hoạch') || title.includes('nhiệm vụ')) {
    return '/study-plans';
  }
  if (category === 'document' || type.includes('document') || title.includes('tài liệu')) {
    return '/documents';
  }
  if (category === 'calendar' || type.includes('schedule') || title.includes('lịch học')) {
    return '/calendar';
  }
  if (category === 'subscription' || category === 'payments' || type.includes('payment') || title.includes('gói') || title.includes('thanh toán')) {
    return '/pricing';
  }
  if (category === 'course' || type.includes('course') || title.includes('môn học') || title.includes('khóa học')) {
    return '/courses';
  }

  return '/dashboard';
}
