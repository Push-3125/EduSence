import React, { useState, useEffect } from 'react';
import { Save, Sliders, AlertCircle, RefreshCw } from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Input } from '../../components/ui/Input';
import { Skeleton } from '../../components/ui/Skeleton';
import { useUIStore } from '../../stores/ui';
import type { QuotaPolicyData } from '../../types/admin';
import {
  useQuotaPolicies,
  useQuotaPoliciesAlias,
  useUpdateQuotaPolicy,
  useUpdateQuotaPolicyAlias,
} from './hooks';

export const AdminQuotasPage: React.FC = () => {
  const addToast = useUIStore((state) => state.addToast);

  // Nối cả nhóm admin-ai-quotas (/admin/ai/quotas) và admin-quotas (/admin/quotas) theo file 08
  const {
    data: aiQuotas,
    isLoading,
    isError,
    refetch,
  } = useQuotaPolicies();
  const { data: aliasQuotas } = useQuotaPoliciesAlias();

  const updatePolicyMutation = useUpdateQuotaPolicy();
  const updateAliasMutation = useUpdateQuotaPolicyAlias();

  const [drafts, setDrafts] = useState<Record<string, QuotaPolicyData>>({});

  useEffect(() => {
    const source = aiQuotas || aliasQuotas || [];
    const nextDrafts: Record<string, QuotaPolicyData> = {};
    source.forEach((p) => {
      nextDrafts[p.plan_code] = { ...p };
    });
    setDrafts(nextDrafts);
  }, [aiQuotas, aliasQuotas]);

  const policies = Object.values(drafts);

  const handleFieldChange = (
    planCode: string,
    field: 'request_limit_per_day' | 'token_limit_per_day' | 'warning_threshold_percent',
    value: number
  ) => {
    setDrafts((prev) => {
      const current = prev[planCode];
      if (!current) return prev;
      return {
        ...prev,
        [planCode]: {
          ...current,
          [field]: value,
        },
      };
    });
  };

  const handleSavePolicy = (planCode: string) => {
    const target = drafts[planCode];
    if (!target) return;

    const payload = {
      request_limit_per_day: Number(target.request_limit_per_day) || 20,
      token_limit_per_day:
        target.token_limit_per_day != null ? Number(target.token_limit_per_day) : null,
      warning_threshold_percent: Number(target.warning_threshold_percent) || 80,
    };

    updatePolicyMutation.mutate(
      { planCode, payload },
      {
        onSuccess: () => {
          updateAliasMutation.mutate({ planCode, payload });
          addToast({
            title: 'Đã lưu chính sách hạn ngạch',
            description: `Hạn ngạch gói ${planCode.toUpperCase()} đã được cập nhật thành ${payload.request_limit_per_day} lượt/ngày.`,
            variant: 'success',
          });
        },
        onError: () => {
          addToast({
            title: 'Không thể cập nhật hạn ngạch',
            description: 'Đã xảy ra lỗi khi lưu chính sách hạn mức. Vui lòng thử lại.',
            variant: 'error',
          });
        },
      }
    );
  };

  return (
    <div className="space-y-6">
      <div className="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155]">
            Chính sách Hạn ngạch AI (Quotas)
          </h1>
          <p className="text-xs sm:text-sm text-[#64748B] mt-0.5">
            Quy định số lượt gọi mô hình ngôn ngữ lớn (LLM), giới hạn token hàng ngày và ngưỡng cảnh báo cho từng gói cước.
          </p>
        </div>
        <Badge variant="lavender">Quota Policies</Badge>
      </div>

      {/* State 1: Loading */}
      {isLoading && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {[1, 2].map((n) => (
            <Card key={n} className="p-6 space-y-4">
              <div className="flex justify-between">
                <Skeleton className="h-5 w-32" />
                <Skeleton className="h-5 w-16" />
              </div>
              <Skeleton className="h-12 w-full rounded-xl" />
              <Skeleton className="h-12 w-full rounded-xl" />
              <Skeleton className="h-12 w-full rounded-xl" />
            </Card>
          ))}
        </div>
      )}

      {/* State 2: Error */}
      {isError && !isLoading && (
        <Card className="p-8 text-center space-y-3 border-red-200 bg-red-50/40">
          <AlertCircle className="w-10 h-10 text-[#EF4444] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">
            Không thể tải chính sách hạn ngạch
          </h2>
          <p className="text-xs text-[#64748B]">
            Đã xảy ra lỗi khi tải cấu hình hạn ngạch AI. Vui lòng thử lại.
          </p>
          <div>
            <Button
              variant="primary"
              size="sm"
              leftIcon={<RefreshCw className="w-4 h-4" />}
              onClick={() => refetch()}
            >
              Thử tải lại
            </Button>
          </div>
        </Card>
      )}

      {/* State 3: Empty */}
      {!isLoading && !isError && policies.length === 0 && (
        <Card className="p-10 text-center space-y-3">
          <Sliders className="w-10 h-10 text-[#7C3AED] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">
            Chưa có cấu hình hạn ngạch nào
          </h2>
          <p className="text-xs text-[#64748B]">
            Hệ thống chưa ghi nhận chính sách hạn mức cho các gói cước.
          </p>
          <div>
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              Tải lại dữ liệu
            </Button>
          </div>
        </Card>
      )}

      {/* State 4: Quota Policy Cards */}
      {!isLoading && !isError && policies.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {policies.map((p) => (
            <Card key={p.id} className="space-y-4">
              <div className="flex items-center justify-between">
                <Badge variant={p.plan_code === 'pro' ? 'primary' : 'neutral'}>
                  {p.plan_name}
                </Badge>
                <span className="text-xs font-mono font-bold text-[#7C3AED]">
                  {p.plan_code.toUpperCase()}
                </span>
              </div>

              <div className="space-y-3">
                <Input
                  label="Số yêu cầu tối đa / ngày (request_limit_per_day)"
                  type="number"
                  min={1}
                  value={String(p.request_limit_per_day)}
                  onChange={(e) =>
                    handleFieldChange(
                      p.plan_code,
                      'request_limit_per_day',
                      Number(e.target.value)
                    )
                  }
                />

                <Input
                  label="Giới hạn Token / ngày (token_limit_per_day)"
                  type="number"
                  min={1000}
                  step={1000}
                  value={String(p.token_limit_per_day ?? 0)}
                  onChange={(e) =>
                    handleFieldChange(
                      p.plan_code,
                      'token_limit_per_day',
                      Number(e.target.value)
                    )
                  }
                />

                <Input
                  label="Ngưỡng cảnh báo % (warning_threshold_percent)"
                  type="number"
                  min={10}
                  max={100}
                  value={String(p.warning_threshold_percent)}
                  onChange={(e) =>
                    handleFieldChange(
                      p.plan_code,
                      'warning_threshold_percent',
                      Number(e.target.value)
                    )
                  }
                />
              </div>

              <div className="pt-2 border-t border-[#E5E7EB] flex items-center justify-between text-xs text-[#94A3B8]">
                <span>
                  Cập nhật bởi: <strong className="text-[#64748B]">{p.updater_email || 'Admin'}</strong>
                </span>
                <Button
                  variant="primary"
                  size="sm"
                  isLoading={updatePolicyMutation.isPending}
                  leftIcon={<Save className="w-4 h-4" />}
                  onClick={() => handleSavePolicy(p.plan_code)}
                >
                  Cập nhật
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
