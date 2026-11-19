import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useQuery } from '@tanstack/vue-query';
import * as coursesApi from '../../api/courses';
import type {
  ChapterDetailData,
  CourseData,
  CourseListData,
  CourseListQueryParams,
} from '../../types';

export function useCourses(params?: MaybeRefOrGetter<CourseListQueryParams | undefined>) {
  const resolvedParams = computed(() => toValue(params));
  return useQuery<CourseListData>({
    queryKey: computed(() => ['courses', resolvedParams.value]),
    queryFn: () => coursesApi.listCourses(resolvedParams.value),
    staleTime: 30 * 1000,
  });
}

export function useCourse(courseId: MaybeRefOrGetter<string | undefined>) {
  const resolvedId = computed(() => toValue(courseId));
  return useQuery<CourseData>({
    queryKey: computed(() => ['courses', resolvedId.value]),
    queryFn: () => coursesApi.getCourse(resolvedId.value!),
    enabled: computed(() => Boolean(resolvedId.value)),
  });
}

export function useCourseChapterDetail(
  courseId: MaybeRefOrGetter<string | undefined>,
  chapterId: MaybeRefOrGetter<string | undefined>,
) {
  const resolvedCourseId = computed(() => toValue(courseId));
  const resolvedChapterId = computed(() => toValue(chapterId));

  return useQuery<ChapterDetailData>({
    queryKey: computed(() => ['courses', resolvedCourseId.value, 'chapters', resolvedChapterId.value]),
    queryFn: () => coursesApi.getCourseChapterDetail(resolvedCourseId.value!, resolvedChapterId.value!),
    enabled: computed(() => Boolean(resolvedCourseId.value && resolvedChapterId.value)),
    staleTime: 60 * 1000,
  });
}
