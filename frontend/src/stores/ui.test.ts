import test from 'node:test';
import assert from 'node:assert/strict';
import { useUIStore } from './ui';

test('addToast immediately replaces old toast after fast-forward threshold and schedules full duration', async () => {
  const store = useUIStore.getState();
  // Reset store state
  useUIStore.setState({ toasts: [] });

  store.addToast({ title: 'Thông báo cũ', variant: 'info' });
  assert.equal(useUIStore.getState().toasts.length, 1);
  assert.equal(useUIStore.getState().toasts[0].title, 'Thông báo cũ');

  // Wait > 350ms so old toast has been visible long enough
  await new Promise((resolve) => setTimeout(resolve, 380));

  useUIStore.getState().addToast({ title: 'Thông báo mới', variant: 'success' });
  const toastsAfterNew = useUIStore.getState().toasts;
  assert.equal(toastsAfterNew.length, 1);
  assert.equal(toastsAfterNew[0].title, 'Thông báo mới');

  // Clean up timer
  useUIStore.getState().removeToast(toastsAfterNew[0].id);
  assert.equal(useUIStore.getState().toasts.length, 0);
});

test('addToast fast-forwards queued toast quickly when triggered back-to-back', async () => {
  useUIStore.setState({ toasts: [] });

  useUIStore.getState().addToast({ title: 'Thông báo 1', variant: 'info' });
  useUIStore.getState().addToast({ title: 'Thông báo 2', variant: 'success' });

  // Immediately after back-to-back trigger, toast 1 is head and toast 2 is queued
  assert.equal(useUIStore.getState().toasts.length, 2);
  assert.equal(useUIStore.getState().toasts[0].title, 'Thông báo 1');
  assert.equal(useUIStore.getState().toasts[1].title, 'Thông báo 2');

  // After ~420ms, toast 1 should have fast-forwarded and toast 2 should be active
  await new Promise((resolve) => setTimeout(resolve, 420));
  const current = useUIStore.getState().toasts;
  assert.equal(current.length, 1);
  assert.equal(current[0].title, 'Thông báo 2');

  useUIStore.getState().removeToast(current[0].id);
});
