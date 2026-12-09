import type {
  CourseProgressResponseData,
  CourseWeaknessAnalysisData,
  DashboardProgressResponseData,
  StudyPlanBoostData,
} from '../types';
import { requestData } from './httpClient';

export async function getDashboard(): Promise<DashboardProgressResponseData> {
  return requestData<DashboardProgressResponseData>('/api/v1/progress/dashboard', {
    method: 'GET',
  });
}

export async function listCourseProgress(): Promise<CourseProgressResponseData[]> {
  return requestData<CourseProgressResponseData[]>('/api/v1/progress/courses', {
    method: 'GET',
  });
}

export async function getCourseProgress(course_id: string): Promise<CourseProgressResponseData> {
  return requestData<CourseProgressResponseData>(`/api/v1/progress/courses/${course_id}`, {
    method: 'GET',
  });
}

export async function recalculateProgress(): Promise<CourseProgressResponseData[]> {
  return requestData<CourseProgressResponseData[]>('/api/v1/progress/recalculate', {
    method: 'POST',
  });
}

export async function getWeaknesses(
  course_id?: string | null,
): Promise<CourseWeaknessAnalysisData[]> {
  return requestData<CourseWeaknessAnalysisData[]>('/api/v1/progress/weaknesses', {
    method: 'GET',
    query: course_id ? { course_id } : undefined,
  });
}

export async function syncWeaknessesToStudyPlan(
  course_id: string,
): Promise<StudyPlanBoostData> {
  return requestData<StudyPlanBoostData>(
    `/api/v1/progress/weaknesses/${course_id}/sync-study-plan`,
    {
      method: 'POST',
    },
  );
}
