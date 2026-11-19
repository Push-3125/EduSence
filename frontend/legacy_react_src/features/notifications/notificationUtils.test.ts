import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { resolveNotificationTargetUrl } from './notificationUtils';

describe('resolveNotificationTargetUrl', () => {
  it('returns explicit target_url when valid path is present', () => {
    assert.equal(
      resolveNotificationTargetUrl({
        target_url: '/assignments',
        category: 'system',
        notification_type: 'info',
        title: 'Thông báo chung',
      }),
      '/assignments',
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
      '/assignments',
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
});
