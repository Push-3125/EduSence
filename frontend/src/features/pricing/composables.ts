import { useQuery } from '@tanstack/vue-query';
import * as subscriptionsApi from '../../api/subscriptions';

export function useCurrentSubscription() {
  return useQuery({
    queryKey: ['subscription', 'current'],
    queryFn: () => subscriptionsApi.getCurrentSubscription(),
  });
}
