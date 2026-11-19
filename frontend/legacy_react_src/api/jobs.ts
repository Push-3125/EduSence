import type { JobDTO } from '../types';
import { requestData } from './httpClient';

export async function getJobStatus(job_id: string): Promise<JobDTO> {
  return requestData<JobDTO>(`/api/v1/jobs/${job_id}`, {
    method: 'GET',
  });
}
