export const PRIORITY_LABELS: Record<string, string> = {
  high: 'Cao',
  medium: 'Trung bình',
  low: 'Bình thường',
}

export const ASSIGNMENT_STATUS_LABELS: Record<string, string> = {
  pending: 'Chưa bắt đầu',
  in_progress: 'Đang làm',
  completed: 'Đã hoàn thành',
}

export const DOCUMENT_STATUS_LABELS: Record<string, string> = {
  pending: 'Đang chờ xử lý',
  processing: 'Đang xử lý',
  embedded: 'AI sẵn sàng',
  failed: 'Xử lý thất bại',
}

export const PLAN_ITEM_STATUS_LABELS: Record<string, string> = {
  pending: 'Chờ duyệt',
  accepted: 'Đã chấp nhận',
  in_progress: 'Đang thực hiện',
  completed: 'Đã hoàn thành',
  dismissed: 'Đã bỏ qua',
}

export const EVENT_TYPE_LABELS: Record<string, string> = {
  class_session: 'Lớp học',
  exam: 'Lịch thi',
  assignment: 'Hạn nộp',
  study_plan_item: 'Kế hoạch',
}

export const NOTIFICATION_CATEGORY_LABELS: Record<string, string> = {
  assignments: 'Bài tập',
  exams: 'Lịch thi',
  progress: 'Tiến độ',
  study_plans: 'Kế hoạch',
  ai: 'Trợ lý AI',
}

export const SUMMARY_TYPE_LABELS: Record<string, string> = {
  brief: 'Ngắn gọn',
  general: 'Tổng quát',
  detailed: 'Chi tiết',
}

export const DIFFICULTY_LABELS: Record<string, string> = {
  easy: 'Cơ bản',
  medium: 'Thông hiểu',
  hard: 'Vận dụng cao',
}

export const QUESTION_TYPE_LABELS: Record<string, string> = {
  multiple_choice: 'Trắc nghiệm',
  essay: 'Tự luận',
}

export const RISK_LABELS: Record<string, string> = {
  on_track: 'Đúng tiến độ',
  at_risk: 'Cần chú ý',
  overdue: 'Quá hạn',
}

export function fileKind(fileType: string): { label: string; icon: string } {
  if (fileType.includes('pdf')) return { label: 'PDF', icon: 'picture_as_pdf' }
  if (fileType.includes('word')) return { label: 'DOCX', icon: 'description' }
  if (fileType.startsWith('image/')) return { label: 'Ảnh', icon: 'image' }
  return { label: 'Tệp', icon: 'draft' }
}
