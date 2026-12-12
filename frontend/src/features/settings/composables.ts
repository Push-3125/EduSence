import { useMutation } from '@tanstack/vue-query';
import * as authApi from '../../api/auth';

export function useChangePassword() {
  return useMutation({
    mutationFn: (payload: { current_password: string; new_password: string }) =>
      authApi.changePassword(payload),
  });
}
