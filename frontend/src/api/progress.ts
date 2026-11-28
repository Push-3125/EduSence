import type {
  CourseProgressResponseData,
  DashboardProgressResponseData,
  WeaknessAnalysisDTO,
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

export async function getWeaknessAnalysis(course_id?: string | null): Promise<WeaknessAnalysisDTO> {
  return requestData<WeaknessAnalysisDTO>('/api/v1/progress/weaknesses', {
    method: 'GET',
    query: course_id ? { course_id } : undefined,
  });
}

export async function syncWeaknessesToStudyPlan(
  course_id: string
): Promise<{ added_items: number }> {
  return requestData<{ added_items: number }>(
    `/api/v1/progress/weaknesses/${course_id}/sync-study-plan`,
    {
      method: 'POST',
    }
  );
}
