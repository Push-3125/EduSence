import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import * as paymentsApi from '../../api/payments';
import * as subscriptionsApi from '../../api/subscriptions';
import type { CreatePaymentQRRequest } from '../../types/payments';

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

export function usePaymentStatus(paymentId: string | null, enabled: boolean) {
  return useQuery({
    queryKey: ['payments', 'status', paymentId],
    queryFn: () => paymentsApi.getPaymentStatus(paymentId!),
    enabled: Boolean(paymentId) && enabled,
    refetchInterval: (query) => {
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
