import { useMutation, useQuery } from '@tanstack/react-query';
import * as authApi from '../../api/auth';
import * as usersApi from '../../api/users';

export function useSettingsProfile() {
  return useQuery({
    queryKey: ['users', 'profile', 'me'],
    queryFn: () => usersApi.getMyProfile(),
  });
}

export function useChangePassword() {
  return useMutation({
    mutationFn: (payload: { current_password: string; new_password: string }) =>
      authApi.changePassword(payload),
  });
}
