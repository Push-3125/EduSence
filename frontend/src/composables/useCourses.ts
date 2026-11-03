import { computed, ref, shallowRef } from 'vue'

import { apiRequest, isAbortedError } from '@/api/client'
import type { Schemas } from '@/api/schema'
import { errorMessage } from '@/utils/format'

type CourseItem = Schemas['CourseData']

const cachedCourses = shallowRef<CourseItem[] | null>(null)
let inFlightPromise: Promise<CourseItem[]> | null = null

/** Clears the in-memory course list cache after a course mutation or sign-out. */
export function invalidateCourses(): void {
  cachedCourses.value = null
  inFlightPromise = null
}

/** Loads the current user's courses for pickers and id-to-name lookups with session caching. */
export function useCourses() {
  const data = shallowRef<CourseItem[] | null>(cachedCourses.value)
  const loading = ref(false)
  const error = ref<string | null>(null)

  async function run(force = false): Promise<void> {
    if (!force && cachedCourses.value !== null) {
      data.value = cachedCourses.value
      return
    }
    loading.value = true
    error.value = null
    try {
      inFlightPromise ??= apiRequest('/api/v1/courses', 'get', { query: { limit: 100 } })
        .then((res) => {
          cachedCourses.value = res.data.items
          return res.data.items
        })
        .finally(() => {
          inFlightPromise = null
        })
      const items = await inFlightPromise
      data.value = items
    } catch (caught) {
      if (!isAbortedError(caught)) {
        error.value = errorMessage(caught)
      }
    } finally {
      loading.value = false
    }
  }

  const courses = computed(() => data.value ?? cachedCourses.value ?? [])
  const courseName = (id?: string | null): string =>
    courses.value.find((course) => course.id === id)?.name ?? ''

  return { data, loading, error, run, courses, courseName, invalidate: invalidateCourses }
}
