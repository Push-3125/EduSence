import type { CourseProgressResponseData, DashboardProgressResponseData } from '../types';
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
