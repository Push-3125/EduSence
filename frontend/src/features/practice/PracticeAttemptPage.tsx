import React, { useState, useEffect } from 'react';
import { useParams, useSearchParams, Link, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  Sparkles,
  Award,
  AlertCircle,
  HelpCircle,
  FileCheck,
  RotateCcw,
} from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Badge } from '../../components/ui/Badge';
import { Skeleton } from '../../components/ui/Skeleton';
import { AIMarkdown } from '../../components/ui/AIMarkdown';
import { useUIStore } from '../../stores/ui';
import {
  useAttemptDetail,
  useQuestionBankDetail,
  useRegradeAttempt,
  useStartAttempt,
  useSubmitAttempt,
} from './hooks';
import { buildAnswerText } from './answerUtils';
import type { RubricCriterionGrade } from '../../types';

export const PracticeAttemptPage: React.FC = () => {
  const { bankId } = useParams<{ bankId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const addToast = useUIStore((state) => state.addToast);

  const attemptIdParam = searchParams.get('attempt_id');
  const [attemptId, setAttemptId] = useState<string | null>(attemptIdParam);

  // Câu trả lời của người dùng: key là question_id, value là chuỗi hoặc option đã chọn
  const [userAnswers, setUserAnswers] = useState<Record<string, string>>({});
  // Trạng thái đang đợi chấm polling
  const [isWaitingForGrading, setIsWaitingForGrading] = useState(false);

  // API Queries & Mutations
  const { data: bankData, isLoading: isLoadingBank } = useQuestionBankDetail(bankId);
  const startAttemptMutation = useStartAttempt();
  const submitAttemptMutation = useSubmitAttempt();
  const regradeAttemptMutation = useRegradeAttempt();

  const {
    data: attemptData,
    isLoading: isLoadingAttempt,
    isError: isAttemptError,
    refetch: refetchAttempt,
  } = useAttemptDetail(attemptId, { shouldPoll: isWaitingForGrading });

  // Tự động tạo lượt làm bài nếu chưa có attempt_id
  useEffect(() => {
    if (!attemptId && bankId && !startAttemptMutation.isPending) {
      startAttemptMutation.mutate(bankId, {
        onSuccess: (data) => {
          setAttemptId(data.attempt_id);
          setSearchParams({ attempt_id: data.attempt_id }, { replace: true });
        },
      });
    }
  }, [attemptId, bankId, startAttemptMutation, setSearchParams]);

  // Cập nhật attemptId khi URL thay đổi
  useEffect(() => {
    if (attemptIdParam && attemptIdParam !== attemptId) {
      setAttemptId(attemptIdParam);
    }
  }, [attemptIdParam, attemptId]);

  // Trạng thái hiện tại từ backend
  const currentStatus = attemptData?.status || 'in_progress';
  const isGraded = currentStatus === 'graded' || Boolean(attemptData?.graded_at);
  const isGradingFailed = currentStatus === 'grading_failed' || currentStatus === 'failed';

  // Đồng bộ isWaitingForGrading khi attemptData đang ở status grading
  useEffect(() => {
    if (attemptData?.status === 'grading' && !isWaitingForGrading) {
      setIsWaitingForGrading(true);
    }
  }, [attemptData?.status, isWaitingForGrading]);

  // Theo dõi kết quả chấm khi polling
  useEffect(() => {
    if (isWaitingForGrading && attemptData) {
      if (attemptData.status === 'graded' || attemptData.graded_at) {
        setIsWaitingForGrading(false);
        addToast({
          title: 'Bài làm đã được chấm',
          description: `AI đã chấm xong bài thi "${attemptData.bank_name}". Điểm số: ${attemptData.total_score} điểm.`,
          variant: 'success',
        });
      } else if (attemptData.status === 'grading_failed' || attemptData.status === 'failed') {
        setIsWaitingForGrading(false);
        addToast({
          title: 'Chấm bài không thành công',
          description: 'Hệ thống AI gặp sự cố khi chấm câu tự luận. Bài làm của bạn đã được bảo toàn an toàn.',
          variant: 'error',
        });
      }
    }
  }, [isWaitingForGrading, attemptData, addToast]);

  // Danh sách câu hỏi: ưu tiên từ attemptData, nếu chưa có thì lấy từ bankData
  const questions =
    (attemptData?.questions && attemptData.questions.length > 0
      ? attemptData.questions
      : bankData?.questions) || [];

  const results = attemptData?.results || [];

  // Xử lý chọn đáp án
  const handleAnswerChange = (questionId: string, val: string) => {
    if (isGraded || isWaitingForGrading) return;
    setUserAnswers((prev) => ({ ...prev, [questionId]: val }));
  };

  // Nộp bài thi (Hỗ trợ HTTP 200, 202, 409)
  const handleSubmit = async () => {
    if (!attemptId || isGraded || isWaitingForGrading) return;

    // Gom dữ liệu câu trả lời qua hàm buildAnswerText
    const answersPayload = questions.map((q) => ({
      question_id: q.id,
      answer_text: buildAnswerText(q.question_type, userAnswers[q.id] || ''),
    }));

    try {
      const res = await submitAttemptMutation.mutateAsync({
        attemptId,
        payload: { answers: answersPayload },
      });

      if (res.status === 'grading' || res.graded_at === null || res.graded_at === undefined) {
        // Trường hợp HTTP 202 Accepted: Chấm nền bất đồng bộ qua Celery
        setIsWaitingForGrading(true);
        addToast({
          title: 'Đã nộp bài thi (Đang chấm nền)',
          description: 'Hệ thống đang xếp hàng chấm điểm tự luận bằng AI. Bạn có thể đợi hoặc làm việc khác...',
          variant: 'info',
        });
      } else {
        // Trường hợp HTTP 200 OK: Chấm điểm xong ngay lập tức
        setIsWaitingForGrading(false);
        addToast({
          title: 'Đã chấm điểm thành công',
          description: `Kết quả thi: ${res.total_score} / ${res.max_score || 10} điểm.`,
          variant: 'success',
        });
      }
    } catch (err: unknown) {
      const errMsg = err instanceof Error ? err.message : 'Không thể nộp bài thi.';
      const isConflict =
        errMsg.includes('409') ||
        errMsg.toLowerCase().includes('already') ||
        errMsg.toLowerCase().includes('graded again');

      addToast({
        title: isConflict ? 'Bài làm đã nộp' : 'Lỗi nộp bài',
        description: isConflict
          ? 'Lượt làm bài này đã được nộp hoặc chấm điểm trước đó, không thể nộp lại.'
          : errMsg,
        variant: isConflict ? 'warning' : 'error',
      });
    }
  };

  // Yêu cầu Chấm lại bài thi (khi gặp lỗi grading_failed)
  const handleRegrade = async () => {
    if (!attemptId || regradeAttemptMutation.isPending) return;
    try {
      await regradeAttemptMutation.mutateAsync(attemptId);
      setIsWaitingForGrading(true);
      addToast({
        title: 'Đã gửi yêu cầu chấm lại',
        description: 'Hệ thống đang xếp hàng chấm lại bài thi của bạn...',
        variant: 'info',
      });
    } catch (err: unknown) {
      const errMsg = err instanceof Error ? err.message : 'Không thể yêu cầu chấm lại.';
      addToast({
        title: 'Lỗi chấm lại',
        description: errMsg,
        variant: 'error',
      });
    }
  };

  // Làm lại bài thi mới
  const handleRetake = async () => {
    if (!bankId) return;
    try {
      const res = await startAttemptMutation.mutateAsync(bankId);
      setUserAnswers({});
      setIsWaitingForGrading(false);
      setAttemptId(res.attempt_id);
      setSearchParams({ attempt_id: res.attempt_id });
      addToast({
        title: 'Bắt đầu lượt làm mới',
        description: 'Chúc bạn đạt điểm cao hơn ở lần thử này!',
        variant: 'success',
      });
    } catch (err) {
      addToast({
        title: 'Lỗi khởi tạo lượt mới',
        description: 'Không thể tạo lượt làm bài.',
        variant: 'error',
      });
    }
  };

  const isLoading = (isLoadingBank || isLoadingAttempt) && !attemptData && !bankData;

  return (
    <div className="space-y-6 max-w-4xl mx-auto pb-12">
      {/* Top Navigation */}
      <div className="flex items-center justify-between">
        <Link
          to="/practice"
          className="inline-flex items-center gap-1.5 text-xs text-[#7C3AED] hover:underline font-bold"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Quay lại Ngân hàng đề
        </Link>

        <div className="flex items-center gap-2 px-3.5 py-1.5 rounded-xl bg-white border border-[#E5E7EB] text-xs font-mono font-bold text-[#6D28D9] tabular-nums shadow-xs">
          <Clock className="w-3.5 h-3.5" />
          <span>
            {isGraded ? 'Đã hoàn thành' : isWaitingForGrading ? 'Đang chấm điểm' : 'Thời gian: Tự do'}
          </span>
        </div>
      </div>

      {/* Loading Skeleton */}
      {isLoading && (
        <div className="space-y-4">
          <Skeleton className="h-28 rounded-2xl" />
          <Skeleton className="h-64 rounded-2xl" />
        </div>
      )}

      {/* Error State */}
      {isAttemptError && !isLoading && (
        <Card className="p-8 text-center space-y-3">
          <AlertCircle className="w-10 h-10 text-rose-500 mx-auto" />
          <p className="text-sm font-semibold text-rose-600">
            Không thể tải thông tin lượt làm bài thi.
          </p>
          <Button variant="outline" size="sm" onClick={() => refetchAttempt()}>
            Tải lại
          </Button>
        </Card>
      )}

      {/* Header Card */}
      {!isLoading && (
        <div className="bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              {currentStatus === 'graded' ? (
                <Badge variant="success">Đã hoàn thành & Chấm điểm</Badge>
              ) : currentStatus === 'grading' || isWaitingForGrading ? (
                <Badge variant="lavender" className="animate-pulse">
                  Đang chấm bài AI...
                </Badge>
              ) : currentStatus === 'submitted' ? (
                <Badge variant="lavender">Đã nộp bài</Badge>
              ) : currentStatus === 'grading_failed' || currentStatus === 'failed' ? (
                <Badge variant="danger">Chấm bài không thành công</Badge>
              ) : (
                <Badge variant="primary">Đang làm bài</Badge>
              )}
              <span className="text-xs font-mono text-[#64748B]">
                {questions.length} câu hỏi
              </span>
            </div>

            <h1 className="text-xl font-extrabold text-[#334155] tracking-tight">
              {attemptData?.bank_name || bankData?.name || 'Bài Luyện Tập'}
            </h1>
            <p className="text-xs text-[#64748B] mt-1">
              {bankData?.description || 'Hệ thống tự động chấm trắc nghiệm và đánh giá tự luận theo Rubric tiêu chí chuẩn.'}
            </p>
          </div>

          {/* Điểm tổng kết khi đã chấm */}
          {isGraded && (
            <div className="px-5 py-3 rounded-2xl bg-[#EDE9FE] border border-[#DDD6FE] text-right shrink-0">
              <span className="text-[10px] font-mono font-bold uppercase text-[#6D28D9] block">
                Điểm tổng kết
              </span>
              <span className="text-2xl font-mono font-extrabold text-[#7C3AED] tabular-nums">
                {attemptData?.total_score !== null && attemptData?.total_score !== undefined
                  ? `${(attemptData.max_score && attemptData.max_score !== 10
                      ? (attemptData.total_score / attemptData.max_score) * 10
                      : attemptData.total_score
                    ).toFixed(1)} / 10`
                  : '—'}
              </span>
            </div>
          )}
        </div>
      )}

      {/* Thông báo Chấm thất bại (grading_failed) kèm nút Chấm lại */}
      {isGradingFailed && (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-rose-900">
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
            <div className="text-xs space-y-1">
              <p className="font-bold">Chấm bài tự luận không thành công</p>
              <p className="text-rose-800">
                Hệ thống AI gặp sự cố hoặc quá thời gian chờ khi đánh giá bài làm. Toàn bộ câu trả lời của bạn đã được bảo toàn an toàn, bạn có thể bấm "Chấm lại" để hệ thống chấm lại ngay.
              </p>
            </div>
          </div>
          <Button
            variant="danger"
            size="sm"
            onClick={handleRegrade}
            isLoading={regradeAttemptMutation.isPending}
            leftIcon={<RotateCcw className="w-3.5 h-3.5" />}
            className="shrink-0 text-xs font-bold"
          >
            Chấm lại
          </Button>
        </div>
      )}

      {/* Thông báo Đang chấm bài (Polling) */}
      {isWaitingForGrading && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 flex items-start justify-between gap-3 text-amber-900">
          <div className="flex items-start gap-3">
            <Sparkles className="w-5 h-5 text-amber-600 shrink-0 mt-0.5 animate-spin" />
            <div className="text-xs space-y-1">
              <p className="font-bold">Đang chấm bài bằng AI...</p>
              <p className="text-amber-800">
                Hệ thống đang tiến hành đối chiếu bài làm của bạn với rubric giáo trình. Bạn có thể đợi ở đây hoặc rời trang làm việc khác; khi có kết quả, thông báo sẽ tự động cập nhật.
              </p>
            </div>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => refetchAttempt()}
            className="shrink-0 text-xs"
          >
            Làm mới kết quả
          </Button>
        </div>
      )}

      {/* Danh sách các câu hỏi */}
      {!isLoading && (
        <div className="space-y-4">
          {questions.map((q, idx) => {
            const resultItem = results.find((r) => r.question_id === q.id);
            const userAns = userAnswers[q.id] || resultItem?.answer_text || '';
            const options = Array.isArray(q.options) ? q.options : null;
            const isEssay = q.question_type === 'essay';

            return (
              <Card key={q.id} className="space-y-4">
                {/* Header câu hỏi */}
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono font-bold text-[#7C3AED] uppercase">
                    Câu 0{idx + 1} • {q.difficulty ? `Mức độ: ${q.difficulty}` : ''}
                  </span>
                  <div className="flex items-center gap-2">
                    <Badge variant="neutral">
                      {isEssay ? 'TỰ LUẬN' : 'TRẮC NGHIỆM'}
                    </Badge>
                    {isGraded && resultItem && (
                      <span className="text-xs font-mono font-bold text-[#7C3AED]">
                        {resultItem.score ?? 0} / {resultItem.max_score ?? (isEssay ? 3 : 1)} điểm
                      </span>
                    )}
                  </div>
                </div>

                {/* Nội dung câu hỏi */}
                <div className="text-sm sm:text-base font-bold text-[#334155] leading-relaxed">
                  <AIMarkdown content={q.content} />
                </div>

                {/* Khu vực lựa chọn trắc nghiệm */}
                {options && options.length > 0 && (
                  <div className="space-y-2 pt-1">
                    {options.map((opt, oIdx) => {
                      const optStr = String(opt);
                      const isChosen = userAns === optStr;

                      return (
                        <button
                          key={oIdx}
                          type="button"
                          disabled={isGraded || isWaitingForGrading}
                          onClick={() => handleAnswerChange(q.id, optStr)}
                          className={`w-full text-left p-3.5 rounded-xl border text-xs sm:text-sm transition-all cursor-pointer disabled:cursor-default ${
                            isChosen
                              ? 'border-[#7C3AED] bg-[#EDE9FE] text-[#6D28D9] font-bold shadow-xs'
                              : 'border-[#E5E7EB] hover:bg-[#F8FAFC] text-[#334155]'
                          }`}
                        >
                          <AIMarkdown content={optStr} className="text-inherit" />
                        </button>
                      );
                    })}
                  </div>
                )}

                {/* Ô nhập văn bản trả lời (cho cả câu tự luận hoặc câu trả lời bằng chữ) */}
                <div className="pt-1">
                  <textarea
                    rows={isEssay ? 4 : 2}
                    disabled={isGraded || isWaitingForGrading}
                    value={userAns}
                    onChange={(e) => handleAnswerChange(q.id, e.target.value)}
                    placeholder={
                      isEssay
                        ? 'Nhập bài làm tự luận của bạn để AI chấm theo rubric...'
                        : 'Hoặc nhập câu trả lời trực tiếp...'
                    }
                    className="w-full p-3.5 rounded-xl border border-[#E5E7EB] bg-[#F8FAFC] focus:bg-white text-xs sm:text-sm text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED] disabled:bg-gray-50 disabled:text-gray-600"
                  />
                </div>

                {/* Khối hiển thị kết quả sau khi chấm */}
                {isGraded && resultItem && (
                  <div className="pt-3 border-t border-[#E5E7EB] space-y-3">
                    {/* Nhận xét & Phản hồi */}
                    {resultItem.feedback && (
                      <div className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200 text-xs text-emerald-900 space-y-1">
                        <div className="font-bold flex items-center gap-1.5 text-emerald-800">
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>Nhận xét từ AI:</span>
                        </div>
                        <AIMarkdown content={resultItem.feedback} className="text-emerald-950" />
                      </div>
                    )}

                    {/* Căn cứ đối chiếu / Rationale */}
                    {resultItem.rationale && (
                      <div className="p-3 rounded-xl bg-violet-50/70 border border-violet-200 text-xs text-violet-900 space-y-1">
                        <div className="font-bold flex items-center gap-1.5 text-violet-800">
                          <HelpCircle className="w-3.5 h-3.5" />
                          <span>Căn cứ lý thuyết:</span>
                        </div>
                        <AIMarkdown content={resultItem.rationale} className="text-violet-950" />
                      </div>
                    )}

                    {/* Đáp án tham khảo */}
                    {resultItem.reference_answer && (
                      <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-800 space-y-1">
                        <div className="font-bold flex items-center gap-1.5 text-slate-700">
                          <FileCheck className="w-3.5 h-3.5" />
                          <span>Đáp án chuẩn tham khảo:</span>
                        </div>
                        <AIMarkdown content={resultItem.reference_answer} />
                      </div>
                    )}

                    {/* Bảng Rubric Breakdown (cho câu tự luận nếu có) */}
                    {resultItem.rubric_breakdown &&
                      Array.isArray(resultItem.rubric_breakdown) &&
                      resultItem.rubric_breakdown.length > 0 && (
                        <div className="space-y-1.5 pt-1">
                          <span className="text-[11px] font-mono font-bold uppercase text-[#64748B] block">
                            Đánh giá chi tiết theo Rubric:
                          </span>
                          <div className="border border-[#E5E7EB] rounded-xl overflow-hidden">
                            <table className="w-full text-left text-xs">
                              <thead className="bg-[#F8FAFC] border-b border-[#E5E7EB] text-[#64748B] font-bold">
                                <tr>
                                  <th className="px-3 py-2">Tiêu chí đánh giá</th>
                                  <th className="px-3 py-2">Điểm đạt</th>
                                  <th className="px-3 py-2">Nhận xét chi tiết</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-[#E5E7EB]">
                                {(resultItem.rubric_breakdown as RubricCriterionGrade[]).map(
                                  (rb, rIdx) => (
                                    <tr key={rIdx} className="hover:bg-[#F8FAFC]">
                                      <td className="px-3 py-2 font-bold text-[#334155]">
                                        {rb.criterion_name}
                                      </td>
                                      <td className="px-3 py-2 font-mono font-bold text-[#7C3AED]">
                                        {rb.awarded_points} / {rb.max_points}
                                      </td>
                                      <td className="px-3 py-2 text-[#64748B]">
                                        {rb.comment}
                                      </td>
                                    </tr>
                                  )
                                )}
                              </tbody>
                            </table>
                          </div>
                        </div>
                      )}
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}

      {/* Action Footer */}
      {!isLoading && (
        <div className="flex justify-end gap-3 pt-4">
          {isGradingFailed ? (
            <div className="flex items-center gap-3">
              <Button
                variant="danger"
                size="md"
                leftIcon={<RotateCcw className="w-4 h-4" />}
                onClick={handleRegrade}
                isLoading={regradeAttemptMutation.isPending}
              >
                Chấm lại bài này
              </Button>
              <Button
                variant="outline"
                size="md"
                onClick={handleRetake}
              >
                Làm lượt mới
              </Button>
              <Button
                variant="outline"
                size="md"
                onClick={() => navigate('/practice')}
              >
                Về danh sách đề
              </Button>
            </div>
          ) : isGraded ? (
            <div className="flex items-center gap-3">
              <Button
                variant="outline"
                size="md"
                leftIcon={<RotateCcw className="w-4 h-4" />}
                onClick={handleRetake}
              >
                Làm lại đề này
              </Button>
              <Button
                variant="primary"
                size="md"
                onClick={() => navigate('/practice')}
              >
                Về danh sách đề
              </Button>
            </div>
          ) : (
            <Button
              variant="primary"
              size="lg"
              disabled={isWaitingForGrading || submitAttemptMutation.isPending}
              isLoading={submitAttemptMutation.isPending}
              onClick={handleSubmit}
              leftIcon={<CheckCircle2 className="w-4 h-4" />}
            >
              Nộp bài & Chấm điểm AI
            </Button>
          )}
        </div>
      )}
    </div>
  );
};
