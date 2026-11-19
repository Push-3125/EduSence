import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as usersApi from '../../api/users';
import { useAuthStore } from '../../stores/auth';
import type { UpdateProfileRequest } from '../../types/users';

export function useMyProfile() {
  return useQuery({
    queryKey: ['users', 'profile', 'me'],
    queryFn: () => usersApi.getMyProfile(),
  });
}

export function useUpdateProfilePut() {
  const queryClient = useQueryClient();
  const authStore = useAuthStore();
  return useMutation({
    mutationFn: (payload: UpdateProfileRequest) => usersApi.updateMyProfilePut(payload),
    onSuccess: (updatedProfile) => {
      authStore.updateUser({
        full_name: updatedProfile.full_name,
        display_name: updatedProfile.display_name ?? null,
        avatar_url: updatedProfile.avatar_url ?? null,
      });
      queryClient.invalidateQueries({ queryKey: ['users', 'profile', 'me'] });
      queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
    },
  });
}

export function useUpdateProfilePatch() {
  const queryClient = useQueryClient();
  const authStore = useAuthStore();
  return useMutation({
    mutationFn: (payload: UpdateProfileRequest) => usersApi.updateMyProfilePatch(payload),
    onSuccess: (updatedProfile) => {
      authStore.updateUser({
        full_name: updatedProfile.full_name,
        display_name: updatedProfile.display_name ?? null,
        avatar_url: updatedProfile.avatar_url ?? null,
      });
      queryClient.invalidateQueries({ queryKey: ['users', 'profile', 'me'] });
      queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
    },
  });
}
