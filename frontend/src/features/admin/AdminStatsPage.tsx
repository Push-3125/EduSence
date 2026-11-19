import React, { useState } from 'react';
import {
  BarChart3,
  Cpu,
  Database,
  Server,
  DollarSign,
  Activity,
  Users,
  FileText,
  AlertCircle,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/Input';
import { Skeleton } from '../../components/ui/Skeleton';
import {
  useSystemOverview,
  useSystemStorage,
  useTopStorageUsers,
  useSystemJobs,
  useAiAnalytics,
  useTopAiUsers,
  useAiTelemetryLogs,
} from './hooks';

export const AdminStatsPage: React.FC = () => {
  // Query parameters for analytics, jobs, top users, and telemetry logs
  const [days, setDays] = useState<number>(30);
  const [topLimit, setTopLimit] = useState<number>(10);

  // Query parameters for GET /admin/ai/logs
  const [logPage, setLogPage] = useState<number>(1);
  const [logPageSize] = useState<number>(20);
  const [logFeature, setLogFeature] = useState<string>('');
  const [logStatus, setLogStatus] = useState<string>('');
  const [logUserId, setLogUserId] = useState<string>('');

  const {
    data: overview,
    isLoading: isOverviewLoading,
    isError: isOverviewError,
    refetch: refetchOverview,
  } = useSystemOverview();

  const { data: storage, isLoading: isStorageLoading } = useSystemStorage();
  const { data: topStorageUsers = [] } = useTopStorageUsers({ limit: topLimit });
  const { data: jobs, isLoading: isJobsLoading } = useSystemJobs({ days });
  const { data: ai, isLoading: isAiLoading } = useAiAnalytics({ days });
  const { data: topAiUsers = [] } = useTopAiUsers({ days, limit: topLimit });

  const { data: logsResult, isLoading: isLogsLoading } = useAiTelemetryLogs({
    page: logPage,
    page_size: logPageSize,
    feature: logFeature || null,
    status: logStatus || null,
    request_status: logStatus || null,
    user_id: logUserId.trim() || null,
  });

  const logs = logsResult?.data || [];
  const logsMeta = logsResult?.meta || {
    page: logPage,
    page_size: logPageSize,
    total_count: logs.length,
    total_pages: 1,
  };

  const isInitialLoading =
    isOverviewLoading || isStorageLoading || isJobsLoading || isAiLoading;

  return (
    <div className="space-y-6">
      {/* Header & Period Filter */}
      <div className="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-extrabold text-[#334155] tracking-tight">
            Thống kê AI & Hệ thống
          </h1>
          <p className="text-xs sm:text-sm text-[#64748B] mt-1">
            Giám sát tổng quan hệ thống, dung lượng lưu trữ, tác vụ nền, phân tích AI và nhật ký truy vấn.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Khoảng thời gian thống kê (days)"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-semibold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option value={7}>7 ngày qua</option>
            <option value={30}>30 ngày qua</option>
            <option value={90}>90 ngày qua</option>
          </select>

          <select
            aria-label="Số lượng Top Users (limit)"
            value={topLimit}
            onChange={(e) => setTopLimit(Number(e.target.value))}
            className="px-3 py-2 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-semibold text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
          >
            <option value={5}>Top 5 người dùng</option>
            <option value={10}>Top 10 người dùng</option>
            <option value={20}>Top 20 người dùng</option>
          </select>

          <Badge variant="success">● Hệ thống ổn định</Badge>
        </div>
      </div>

      {/* State 1: Loading */}
      {isInitialLoading && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((n) => (
            <Card key={n} className="p-5 space-y-2">
              <Skeleton className="h-4 w-32" />
              <Skeleton className="h-8 w-24" />
            </Card>
          ))}
        </div>
      )}

      {/* State 2: Error */}
      {isOverviewError && !isInitialLoading && (
        <Card className="p-8 text-center space-y-3 border-red-200 bg-red-50/40">
          <AlertCircle className="w-10 h-10 text-[#EF4444] mx-auto" />
          <h2 className="text-base font-bold text-[#334155]">
            Không thể tải dữ liệu thống kê hệ thống
          </h2>
          <p className="text-xs text-[#64748B]">
            Đã xảy ra lỗi khi lấy báo cáo tổng quan và phân tích AI. Vui lòng thử lại.
          </p>
          <div>
            <Button variant="primary" size="sm" onClick={() => refetchOverview()}>
              Thử tải lại
            </Button>
          </div>
        </Card>
      )}

      {/* Metric Bento Cards (System Overview + AI Analytics + Storage) */}
      {!isInitialLoading && !isOverviewError && overview && ai && storage && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="flex items-center justify-between">
              <div>
                <p className="text-xs text-[#64748B] font-semibold">
                  Tổng yêu cầu AI ({days} ngày)
                </p>
                <p className="text-2xl font-mono font-extrabold text-[#334155] mt-1 tabular-nums">
                  {ai.total_requests.toLocaleString()}
                </p>
                <p className="text-[11px] text-[#94A3B8] mt-0.5">
                  Người dùng hoạt động: {overview.active_users}/{overview.total_users}
                </p>
              </div>
              <Cpu className="w-8 h-8 text-[#6D28D9] shrink-0" strokeWidth={2.2} />
            </Card>

            <Card className="flex items-center justify-between">
              <div>
                <p className="text-xs text-[#64748B] font-semibold">Tổng Tokens tiêu thụ</p>
                <p className="text-2xl font-mono font-extrabold text-[#334155] mt-1 tabular-nums">
                  {(ai.total_tokens / 1000).toFixed(0)}k
                </p>
                <p className="text-[11px] text-[#94A3B8] mt-0.5">
                  Độ trễ TB: {ai.average_latency_ms}ms
                </p>
              </div>
              <Activity className="w-8 h-8 text-indigo-700 shrink-0" strokeWidth={2.2} />
            </Card>

            <Card className="flex items-center justify-between">
              <div>
                <p className="text-xs text-[#64748B] font-semibold">Chi phí ước tính</p>
                <p className="text-2xl font-mono font-extrabold text-emerald-600 mt-1 tabular-nums">
                  ${ai.estimated_cost}
                </p>
                <p className="text-[11px] text-[#94A3B8] mt-0.5">
                  Chunks đã nhúng: {overview.embedded_chunks}/{overview.total_chunks}
                </p>
              </div>
              <DollarSign className="w-8 h-8 text-emerald-700 shrink-0" strokeWidth={2.2} />
            </Card>

            <Card className="flex items-center justify-between">
              <div>
                <p className="text-xs text-[#64748B] font-semibold">Dung lượng lưu trữ</p>
                <p className="text-2xl font-mono font-extrabold text-[#334155] mt-1 tabular-nums">
                  {(storage.total_bytes / (1024 * 1024)).toFixed(0)} MB
                </p>
                <p className="text-[11px] text-[#94A3B8] mt-0.5">
                  Tổng tài liệu: {storage.total_documents}
                </p>
              </div>
              <Database className="w-8 h-8 text-amber-700 shrink-0" strokeWidth={2.2} />
            </Card>
          </div>

          {/* Feature Breakdown & System Jobs Bento Cards */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="space-y-4">
              <h2 className="text-base font-extrabold text-[#334155] flex items-center gap-2">
                <BarChart3 className="w-5 h-5 text-[#6D28D9]" strokeWidth={2.2} />
                Mức tiêu thụ AI theo tính năng & mô hình
              </h2>

              <div className="space-y-3">
                {ai.by_feature.map((f) => {
                  const pct = Math.min(
                    100,
                    Math.round((f.total_tokens / (ai.total_tokens || 1)) * 100)
                  );
                  return (
                    <div
                      key={f.feature}
                      className="p-3.5 rounded-xl border border-[#E5E7EB] space-y-2"
                    >
                      <div className="flex justify-between items-center text-xs">
                        <span className="font-mono font-bold text-[#334155] uppercase">
                          {f.feature}
                        </span>
                        <Badge variant="lavender">{f.total_requests} requests</Badge>
                      </div>
                      <div className="w-full h-1.5 bg-[#E5E7EB] rounded-full overflow-hidden">
                        <div
                          className="h-full bg-[#7C3AED] rounded-full"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <div className="flex justify-between items-center text-xs font-mono text-[#64748B] tabular-nums">
                        <span>
                          {f.total_tokens.toLocaleString()} tokens ({pct}%) • ${f.estimated_cost}
                        </span>
                        <span>Độ trễ TB: {f.average_latency_ms}ms</span>
                      </div>
                    </div>
                  );
                })}
              </div>

              {ai.by_model.length > 0 && (
                <div className="pt-2 border-t border-[#E5E7EB] flex flex-wrap items-center justify-between gap-2 text-xs text-[#64748B]">
                  <span>
                    Mô hình chính: <strong className="font-mono text-[#334155]">{ai.by_model[0].model_name}</strong>
                  </span>
                  <span>
                    Tỷ lệ thành công:{' '}
                    <strong className="text-emerald-600">
                      {ai.by_status.find((s) => s.request_status === 'success')?.total_requests ?? 0}
                    </strong>{' '}
                    / {ai.total_requests}
                  </span>
                </div>
              )}
            </Card>

            {jobs && (
              <Card className="space-y-4">
                <h2 className="text-base font-extrabold text-[#334155] flex items-center gap-2">
                  <Server className="w-5 h-5 text-[#6D28D9]" strokeWidth={2.2} />
                  Tác vụ nền & Lưu trữ hệ thống
                </h2>

                <div className="bg-[#F8FAFC] border border-[#E5E7EB] p-4 rounded-xl space-y-2.5 text-xs text-[#334155]">
                  <div className="flex justify-between items-center">
                    <span className="text-[#64748B]">Trạng thái Worker:</span>
                    <Badge variant="success">{jobs.worker_status}</Badge>
                  </div>
                  <div className="flex justify-between font-mono tabular-nums">
                    <span className="text-[#64748B] font-sans">Tổng công việc ({jobs.days} ngày):</span>
                    <span className="font-bold">{jobs.total_jobs}</span>
                  </div>
                  <div className="flex justify-between font-mono tabular-nums">
                    <span className="text-[#64748B] font-sans">Hoàn thành / Đang chạy / Hàng đợi:</span>
                    <span className="font-bold text-emerald-600">
                      {jobs.completed_jobs} / {jobs.running_jobs} / {jobs.queued_jobs}
                    </span>
                  </div>
                  <div className="flex justify-between font-mono tabular-nums">
                    <span className="text-[#64748B] font-sans">Thất bại (Tỷ lệ lỗi):</span>
                    <span className="font-bold text-red-600">
                      {jobs.failed_jobs} ({jobs.failure_rate}%)
                    </span>
                  </div>
                </div>

                {/* Storage breakdown by status */}
                <div className="grid grid-cols-3 gap-2 pt-1">
                  {storage.by_status.map((st) => (
                    <div
                      key={st.status}
                      className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] text-center"
                    >
                      <span className="text-[11px] font-mono uppercase text-[#64748B] block">
                        {st.status}
                      </span>
                      <span className="text-sm font-extrabold text-[#334155] font-mono">
                        {st.count} tài liệu
                      </span>
                    </div>
                  ))}
                </div>
              </Card>
            )}
          </div>

          {/* Top AI Users & Top Storage Users */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="space-y-3">
              <h2 className="text-sm sm:text-base font-extrabold text-[#334155] flex items-center gap-2">
                <Users className="w-4.5 h-4.5 text-[#7C3AED]" />
                Người dùng sử dụng AI nhiều nhất
              </h2>
              <div className="space-y-2">
                {topAiUsers.map((u) => (
                  <div
                    key={u.user_id}
                    className="p-3 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] flex items-center justify-between text-xs"
                  >
                    <div>
                      <p className="font-bold text-[#334155]">{u.full_name}</p>
                      <p className="font-mono text-[#64748B]">{u.email}</p>
                    </div>
                    <div className="text-right font-mono">
                      <span className="font-bold text-[#7C3AED] block">
                        {u.total_requests} requests ({u.total_tokens.toLocaleString()} tokens)
                      </span>
                      <span className="text-[#64748B]">${u.estimated_cost}</span>
                    </div>
                  </div>
                ))}
              </div>
            </Card>

            <Card className="space-y-3">
              <h2 className="text-sm sm:text-base font-extrabold text-[#334155] flex items-center gap-2">
                <FileText className="w-4.5 h-4.5 text-[#7C3AED]" />
                Người dùng lưu trữ nhiều nhất
              </h2>
              <div className="space-y-2">
                {topStorageUsers.map((u) => (
                  <div
                    key={u.user_id}
                    className="p-3 rounded-xl bg-[#F8FAFC] border border-[#E5E7EB] flex items-center justify-between text-xs"
                  >
                    <div>
                      <p className="font-bold text-[#334155]">{u.full_name}</p>
                      <p className="font-mono text-[#64748B]">{u.email}</p>
                    </div>
                    <div className="text-right font-mono">
                      <span className="font-bold text-[#334155] block">
                        {(u.total_bytes / (1024 * 1024)).toFixed(1)} MB
                      </span>
                      <span className="text-[#64748B]">{u.document_count} tài liệu</span>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </>
      )}

      {/* AI Telemetry Logs Table (GET /admin/ai/logs: page, page_size, feature, status, request_status, user_id) */}
      <Card className="space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-[#E5E7EB]">
          <div>
            <h2 className="text-base font-extrabold text-[#334155]">
              Nhật ký truy vấn AI (Telemetry Logs)
            </h2>
            <p className="text-xs text-[#64748B]">
              Lịch sử chi tiết các lệnh gọi LLM, độ trễ và trạng thái xử lý.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Lọc nhật ký theo tính năng"
              value={logFeature}
              onChange={(e) => {
                setLogFeature(e.target.value);
                setLogPage(1);
              }}
              className="px-3 py-1.5 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-medium text-[#334155]"
            >
              <option value="">Mọi tính năng</option>
              <option value="rag_chat">rag_chat</option>
              <option value="question_generation">question_generation</option>
              <option value="document_summarization">document_summarization</option>
            </select>

            <select
              aria-label="Lọc nhật ký theo trạng thái"
              value={logStatus}
              onChange={(e) => {
                setLogStatus(e.target.value);
                setLogPage(1);
              }}
              className="px-3 py-1.5 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] text-xs font-medium text-[#334155]"
            >
              <option value="">Mọi trạng thái</option>
              <option value="success">Thành công (success)</option>
              <option value="failed">Thất bại (failed)</option>
            </select>

            <div className="w-44">
              <Input
                placeholder="Lọc theo user_id..."
                value={logUserId}
                onChange={(e) => {
                  setLogUserId(e.target.value);
                  setLogPage(1);
                }}
              />
            </div>
          </div>
        </div>

        {isLogsLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-10 w-full rounded-xl" />
            <Skeleton className="h-10 w-full rounded-xl" />
          </div>
        ) : logs.length === 0 ? (
          <p className="text-xs text-[#64748B] text-center py-6">
            Không có bản ghi nhật ký AI nào khớp với bộ lọc hiện tại.
          </p>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-[#E5E7EB] text-[#64748B]">
                    <th className="py-2.5 px-3 font-semibold">Thời gian</th>
                    <th className="py-2.5 px-3 font-semibold">Tính năng</th>
                    <th className="py-2.5 px-3 font-semibold">Mô hình</th>
                    <th className="py-2.5 px-3 font-semibold">Tokens</th>
                    <th className="py-2.5 px-3 font-semibold">Độ trễ</th>
                    <th className="py-2.5 px-3 font-semibold">Chi phí</th>
                    <th className="py-2.5 px-3 font-semibold">Trạng thái</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E7EB]">
                  {logs.map((log) => (
                    <tr key={log.id} className="hover:bg-[#F8FAFC]">
                      <td className="py-2.5 px-3 font-mono text-[#64748B]">
                        {new Date(log.created_at).toLocaleString('vi-VN')}
                      </td>
                      <td className="py-2.5 px-3 font-mono font-bold text-[#334155]">
                        {log.feature}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[#6D28D9]">
                        {log.model_name}
                      </td>
                      <td className="py-2.5 px-3 font-mono">
                        {log.total_tokens} ({log.prompt_tokens}/{log.completion_tokens})
                      </td>
                      <td className="py-2.5 px-3 font-mono">
                        {log.latency_ms ?? 0}ms
                      </td>
                      <td className="py-2.5 px-3 font-mono text-emerald-600">
                        ${log.estimated_cost}
                      </td>
                      <td className="py-2.5 px-3">
                        <Badge
                          variant={log.request_status === 'success' ? 'success' : 'danger'}
                        >
                          {log.request_status}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="pt-2 flex items-center justify-between text-xs text-[#64748B]">
              <span>
                Trang <strong>{logsMeta.page}</strong> / {logsMeta.total_pages} (
                {logsMeta.total_count} bản ghi)
              </span>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={logsMeta.page <= 1}
                  leftIcon={<ChevronLeft className="w-3.5 h-3.5" />}
                  onClick={() => setLogPage((p) => Math.max(1, p - 1))}
                >
                  Trước
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={logsMeta.page >= logsMeta.total_pages}
                  rightIcon={<ChevronRight className="w-3.5 h-3.5" />}
                  onClick={() => setLogPage((p) => Math.min(logsMeta.total_pages, p + 1))}
                >
                  Sau
                </Button>
              </div>
            </div>
          </>
        )}
      </Card>
    </div>
  );
};
