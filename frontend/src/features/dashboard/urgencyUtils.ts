export type UrgencyLevel = 'safe' | 'warning' | 'danger';

export interface DeadlineUrgencyMeta {
  level: UrgencyLevel;
  iconColorClass: string;
  label: string;
}

/**
 * Phân loại mức độ khẩn cấp của hạn nộp / lịch thi dựa trên thời gian:
 * - Xanh (safe): An toàn, còn nhiều thời gian (> 5 ngày) hoặc đã hoàn thành -> có thể làm bất kỳ lúc nào
 * - Vàng (warning): Chú ý, sắp đến hạn (trong vòng 1 - 5 ngày) -> cần làm ngay để kịp tiến độ
 * - Đỏ (danger): Nguy hiểm, đã trễ tiến độ hoặc còn dưới 24 giờ -> cần làm gấp
 */
export function getDeadlineUrgency(
  startTime: string | null | undefined,
  status?: string | null,
  nowMs: number = Date.now()
): DeadlineUrgencyMeta {
  if (status === 'completed') {
    return {
      level: 'safe',
      iconColorClass: 'text-emerald-600',
      label: 'An toàn: Có thể làm bất kỳ lúc nào',
    };
  }

  if (status === 'overdue') {
    return {
      level: 'danger',
      iconColorClass: 'text-red-600',
      label: 'Nguy hiểm: Làm gấp, đã trễ tiến độ',
    };
  }

  if (!startTime) {
    return {
      level: 'warning',
      iconColorClass: 'text-amber-500',
      label: 'Chú ý: Cần làm ngay để kịp tiến độ',
    };
  }

  const targetMs = new Date(startTime).getTime();
  if (Number.isNaN(targetMs)) {
    return {
      level: 'warning',
      iconColorClass: 'text-amber-500',
      label: 'Chú ý: Cần làm ngay để kịp tiến độ',
    };
  }

  const diffHours = (targetMs - nowMs) / (1000 * 60 * 60);

  if (diffHours <= 24) {
    return {
      level: 'danger',
      iconColorClass: 'text-red-600',
      label: 'Nguy hiểm: Làm gấp, đã trễ tiến độ',
    };
  }

  if (diffHours <= 24 * 5) {
    return {
      level: 'warning',
      iconColorClass: 'text-amber-500',
      label: 'Chú ý: Cần làm ngay để kịp tiến độ',
    };
  }

  return {
    level: 'safe',
    iconColorClass: 'text-emerald-600',
    label: 'An toàn: Có thể làm bất kỳ lúc nào',
  };
}
