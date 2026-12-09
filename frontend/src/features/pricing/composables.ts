import { computed, toValue, type MaybeRefOrGetter } from 'vue';
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query';
import * as paymentsApi from '../../api/payments';
import * as subscriptionsApi from '../../api/subscriptions';
import type { CreatePaymentQRRequest } from '../../types/payments';

export function useSubscriptionPlans() {
  return useQuery({
    queryKey: ['subscriptions', 'plans'],
    queryFn: () => subscriptionsApi.getSubscriptionPlans(),
    staleTime: 60_000,
  });
}

export function useCurrentSubscription() {
  return useQuery({
    queryKey: ['subscriptions', 'current'],
    queryFn: () => subscriptionsApi.getCurrentSubscription(),
  });
}

export function useSubscriptionHistory() {
  return useQuery({
    queryKey: ['subscriptions', 'history'],
    queryFn: () => subscriptionsApi.listSubscriptionHistory(),
  });
}

export function useCancelSubscription() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => subscriptionsApi.cancelSubscription(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['subscriptions'] });
      queryClient.invalidateQueries({ queryKey: ['auth', 'me'] });
    },
  });
}

export function useCreatePaymentQr() {
  return useMutation({
    mutationFn: (payload?: CreatePaymentQRRequest) =>
      paymentsApi.createPaymentQr(payload ?? { plan_code: 'pro' }),
  });
}

export function usePaymentStatus(
  paymentId: MaybeRefOrGetter<string | null | undefined>,
  enabled: MaybeRefOrGetter<boolean>
) {
  return useQuery({
    queryKey: computed(() => ['payments', 'status', toValue(paymentId)]),
    queryFn: () => paymentsApi.getPaymentStatus(toValue(paymentId)!),
    enabled: computed(() => Boolean(toValue(paymentId)) && Boolean(toValue(enabled))),
    refetchInterval: (query) => {
      if (!toValue(enabled)) return false;
      const status = query.state.data?.status;
      if (
        status === 'completed' ||
        status === 'paid' ||
        status === 'failed' ||
        status === 'cancelled' ||
        status === 'expired'
      ) {
        return false;
      }
      return 3000;
    },
  });
}
