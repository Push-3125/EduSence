import { useQuery } from '@tanstack/vue-query';
import * as practiceApi from '../../api/practice';
import type { AttemptDetailDTO, PaginatedResult } from '../../types';

export function usePracticeAttempts() {
  return useQuery<PaginatedResult<AttemptDetailDTO[], Record<string, unknown> | null>>({
    queryKey: ['practice', 'attempts'],
    queryFn: () => practiceApi.listAttempts(),
  });
}
