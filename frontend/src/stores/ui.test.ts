import test from 'node:test';
import assert from 'node:assert/strict';
import { createPinia, setActivePinia } from 'pinia';
import { useUIStore } from './ui';

test('addToast immediately replaces old toast after fast-forward threshold and schedules full duration', async () => {
  setActivePinia(createPinia());
  const store = useUIStore();
  store.toasts = [];

  store.addToast({ title: 'Thông báo cũ', variant: 'info' });
  assert.equal(store.toasts.length, 1);
  assert.equal(store.toasts[0].title, 'Thông báo cũ');

  // Wait > 350ms so old toast has been visible long enough
  await new Promise((resolve) => setTimeout(resolve, 380));

  store.addToast({ title: 'Thông báo mới', variant: 'success' });
  assert.equal(store.toasts.length, 1);
  assert.equal(store.toasts[0].title, 'Thông báo mới');

  // Clean up timer
  store.removeToast(store.toasts[0].id);
  assert.equal(store.toasts.length, 0);
});

test('addToast fast-forwards queued toast quickly when triggered back-to-back', async () => {
  setActivePinia(createPinia());
  const store = useUIStore();
  store.toasts = [];

  store.addToast({ title: 'Thông báo 1', variant: 'info' });
  store.addToast({ title: 'Thông báo 2', variant: 'success' });

  // Immediately after back-to-back trigger, toast 1 is head and toast 2 is queued
  assert.equal(store.toasts.length, 2);
  assert.equal(store.toasts[0].title, 'Thông báo 1');
  assert.equal(store.toasts[1].title, 'Thông báo 2');

  // After ~420ms, toast 1 should have fast-forwarded and toast 2 should be active
  await new Promise((resolve) => setTimeout(resolve, 420));
  assert.equal(store.toasts.length, 1);
  assert.equal(store.toasts[0].title, 'Thông báo 2');

  store.removeToast(store.toasts[0].id);
});
