import type { ProfileData, UpdateProfileRequest } from '../types';
import { requestData } from './httpClient';

export async function getMyProfile(): Promise<ProfileData> {
  return requestData<ProfileData>('/api/v1/users/profile/me', {
    method: 'GET',
  });
}

export async function updateMyProfilePut(payload: UpdateProfileRequest): Promise<ProfileData> {
  return requestData<ProfileData>('/api/v1/users/profile/me', {
    method: 'PUT',
    body: payload,
  });
}

export async function updateMyProfilePatch(payload: UpdateProfileRequest): Promise<ProfileData> {
  return requestData<ProfileData>('/api/v1/users/profile/me', {
    method: 'PATCH',
    body: payload,
  });
}
