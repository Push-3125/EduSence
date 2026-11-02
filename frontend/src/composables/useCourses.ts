import { computed } from 'vue'

import { apiRequest } from '@/api/client'
import { useAsync } from './useAsync'

/** Loads the current user's courses for pickers and id-to-name lookups. */
export function useCourses() {
  const state = useAsync(async () => {
    const { data } = await apiRequest('/api/v1/courses', 'get', { query: { limit: 100 } })
    return data.items
  })

  const courses = computed(() => state.data.value ?? [])
  const courseName = (id?: string | null): string =>
    courses.value.find((course) => course.id === id)?.name ?? ''

  return { ...state, courses, courseName }
}
