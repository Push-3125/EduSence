import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { resolveNotificationTargetUrl } from './notificationUtils';

describe('resolveNotificationTargetUrl', () => {
  it('returns explicit target_url when valid path is present', () => {
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: '/courses',
        category: 'system',
        notification_type: 'info',
        title: 'Thông báo chung',
      }),
      '/courses',
    );
  });

  it('normalizes removed /assignments paths to /courses (BS-07)', () => {
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: '/assignments',
        category: 'assignments',
        notification_type: 'deadline_reminder',
      }),
      '/courses',
    );
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: '/assignments?course_id=123',
        category: 'assignments',
        notification_type: 'deadline_reminder',
      }),
      '/courses',
    );
  });

  it('falls back to category/type/title mapping when target_url is null or empty', () => {
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: null,
        category: 'deadline',
        notification_type: 'deadline_reminder',
        title: 'Sắp đến hạn bài tập',
      }),
      '/courses',
    );
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: '',
        category: 'system',
        notification_type: 'exam_alert',
        title: 'Nhắc lịch thi trực tuyến',
      }),
      '/exams',
    );
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: null,
        category: 'system',
        notification_type: 'study_plan_created',
        title: 'Kế hoạch học tập mới',
      }),
      '/study-plans',
    );
  });

  it('defaults to /dashboard when no specific category or keyword matches', () => {
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: null,
        category: 'system',
        notification_type: 'welcome',
        title: 'Chào mừng bạn đến với EduSense',
      }),
      '/dashboard',
    );
  });

  it('normalizes legacy 404 target_urls and handles plural categories (BS-08)', () => {
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: '/exams/1234-5678',
        category: 'exams',
        notification_type: 'exam_reminder',
      }),
      '/exams',
    );
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: '/admin/payments',
        category: 'payments',
        notification_type: 'payment_review',
      }),
      '/admin/stats',
    );
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: '/practice/bank-1/attempt?attempt_id=att-1',
        category: 'practice',
        notification_type: 'practice_graded',
      }),
      '/practice/bank-1/attempt?attempt_id=att-1',
    );
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: null,
        category: 'ai',
        notification_type: 'notebooklm_session_expired',
      }),
      '/admin/stats',
    );
  });
});
