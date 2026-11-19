import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as usersApi from '../../api/users';
import type { UpdateProfileRequest } from '../../types/users';

export function useMyProfile() {
  return useQuery({
    queryKey: ['users', 'profile', 'me'],
    queryFn: () => usersApi.getMyProfile(),
  });
}

export function useUpdateProfilePut() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: UpdateProfileRequest) => usersApi.updateMyProfilePut(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users', 'profile', 'me'] });
      queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
    },
  });
}

export function useUpdateProfilePatch() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: UpdateProfileRequest) => usersApi.updateMyProfilePatch(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users', 'profile', 'me'] });
      queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
    },
  });
}
