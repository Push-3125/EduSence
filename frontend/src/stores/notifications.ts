import { ref } from 'vue'
import { defineStore } from 'pinia'

import { apiRequest } from '@/api/client'

export const useNotificationStore = defineStore('notifications', () => {
  const unreadCount = ref(0)

  async function refreshUnread(): Promise<void> {
    try {
      const { data } = await apiRequest('/api/v1/notifications/unread-count', 'get')
      unreadCount.value = data.unread_count
    } catch {
      // The badge is decorative; the notifications page reports real errors.
    }
  }

  return { unreadCount, refreshUnread }
})
