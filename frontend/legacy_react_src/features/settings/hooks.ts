import { useMutation, useQuery } from '@tanstack/react-query';
import * as authApi from '../../api/auth';
import * as usersApi from '../../api/users';
import type { PasswordResetRequest } from '../../types/auth';

export function useSettingsProfile() {
  return useQuery({
    queryKey: ['users', 'profile', 'me'],
    queryFn: () => usersApi.getMyProfile(),
  });
}

export function useRequestPasswordReset() {
  return useMutation({
    mutationFn: (payload: PasswordResetRequest) => authApi.requestPasswordReset(payload),
  });
}
