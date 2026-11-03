import { ApiError } from '@/api/client'

const DAY_LABELS = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy']
const SHORT_DAY_LABELS = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

export function formatDate(value: string | Date): string {
  const date = new Date(value)
  return `${pad(date.getDate())}/${pad(date.getMonth() + 1)}/${date.getFullYear()}`
}

export function formatTime(value: string | Date): string {
  const date = new Date(value)
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function formatDateTime(value: string | Date): string {
  return `${formatTime(value)} ${formatDate(value)}`
}

export function dayLabel(value: string | Date): string {
  return DAY_LABELS[new Date(value).getDay()] ?? ''
}

export function shortDayLabel(value: string | Date): string {
  return SHORT_DAY_LABELS[new Date(value).getDay()] ?? ''
}

/** Formats a Date as YYYY-MM-DD in local time, the format of date query params. */
export function toIsoDate(value: Date): string {
  return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`
}

/** Formats a Date for an <input type="datetime-local">. */
export function toDateTimeInput(value: string | Date): string {
  const date = new Date(value)
  return `${toIsoDate(date)}T${formatTime(date)}`
}

export function startOfWeek(value: Date): Date {
  const date = new Date(value.getFullYear(), value.getMonth(), value.getDate())
  date.setDate(date.getDate() - ((date.getDay() + 6) % 7))
  return date
}

export function addDays(value: Date, days: number): Date {
  const date = new Date(value)
  date.setDate(date.getDate() + days)
  return date
}

export function daysUntil(value: string | Date, now: Date = new Date()): number {
  const target = new Date(value)
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const end = new Date(target.getFullYear(), target.getMonth(), target.getDate()).getTime()
  return Math.round((end - start) / 86_400_000)
}

export function formatRelative(value: string | Date, now: Date = new Date()): string {
  const minutes = Math.floor((now.getTime() - new Date(value).getTime()) / 60_000)
  if (minutes < 1) return 'Vừa xong'
  if (minutes < 60) return `${minutes} phút trước`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} giờ trước`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days} ngày trước`
  return formatDate(value)
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let value = bytes
  let unit = 'B'
  for (const next of units) {
    if (value < 1024) break
    value /= 1024
    unit = next
  }
  return `${value.toFixed(value >= 100 ? 0 : 1)} ${unit}`
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat('vi-VN').format(value)
}

export function initials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean)
  const first = words[words.length - 2]?.[0] ?? ''
  const last = words[words.length - 1]?.[0] ?? '?'
  return `${first}${last}`.toUpperCase()
}

const STATUS_MESSAGES: Record<number, string> = {
  0: 'Không thể kết nối tới máy chủ. Vui lòng kiểm tra mạng và thử lại.',
  401: 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.',
  403: 'Bạn không có quyền thực hiện thao tác này.',
  404: 'Không tìm thấy dữ liệu yêu cầu.',
  413: 'Tệp vượt quá dung lượng cho phép (tối đa 20MB).',
  415: 'Định dạng tệp không được hỗ trợ.',
  422: 'Dữ liệu chưa hợp lệ. Vui lòng kiểm tra lại.',
}

const ENGLISH_MESSAGE_TRANSLATIONS: Array<[RegExp, string]> = [
  [/already exists|already registered|duplicate/i, 'Dữ liệu hoặc email này đã tồn tại trên hệ thống.'],
  [/invalid credentials|incorrect email or password/i, 'Email hoặc mật khẩu không chính xác.'],
  [/inactive user|deactivated|suspended/i, 'Tài khoản của bạn hiện đang bị tạm khóa.'],
  [/invalid.*token|expired.*token|reset token/i, 'Mã xác nhận không hợp lệ hoặc đã hết hạn.'],
  [/password.*requirements|password.*strength/i, 'Mật khẩu chưa đáp ứng yêu cầu bảo mật.'],
  [/already submitted|attempt.*completed/i, 'Bài luyện tập này đã được nộp trước đó.'],
  [/not embedded|not ready|processing/i, 'Tài liệu chưa hoàn tất xử lý nên chưa thể dùng cho AI.'],
  [/end_date.*start_date|end_time.*start_time/i, 'Thời gian kết thúc phải sau thời gian bắt đầu.'],
  [/unsupported file|file type/i, 'Định dạng tệp không được hỗ trợ.'],
]

interface ValidationDetailItem {
  loc?: unknown
  msg?: unknown
}

function isValidationDetailItem(item: unknown): item is ValidationDetailItem {
  return typeof item === 'object' && item !== null
}

function translateValidationMsg(msg: string): string {
  if (/valid email/i.test(msg)) return 'Email không đúng định dạng.'
  if (/at least (\d+) character/i.test(msg)) {
    const match = msg.match(/at least (\d+) character/i)
    return `Cần tối thiểu ${match?.[1] ?? ''} ký tự.`
  }
  if (/at most (\d+) character/i.test(msg)) {
    const match = msg.match(/at most (\d+) character/i)
    return `Tối đa ${match?.[1] ?? ''} ký tự.`
  }
  if (/field required|missing/i.test(msg)) return 'Trường này là bắt buộc.'
  for (const [pattern, viText] of ENGLISH_MESSAGE_TRANSLATIONS) {
    if (pattern.test(msg)) return viText
  }
  return 'Giá trị chưa hợp lệ.'
}

/** Extracts field-level validation errors from a FastAPI 422 VALIDATION_ERROR response. */
export function extractFieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError) || !Array.isArray(error.details)) return {}
  const result: Record<string, string> = {}
  for (const item of error.details) {
    if (!isValidationDetailItem(item) || !Array.isArray(item.loc)) continue
    const lastSegment = item.loc[item.loc.length - 1]
    const field = typeof lastSegment === 'string' ? lastSegment : String(lastSegment ?? '')
    if (!field || field === 'body') continue
    const rawMsg = typeof item.msg === 'string' ? item.msg : ''
    result[field] = translateValidationMsg(rawMsg)
  }
  return result
}

function translateKnownBackendMessage(message: string): string | null {
  for (const [pattern, viText] of ENGLISH_MESSAGE_TRANSLATIONS) {
    if (pattern.test(message)) return viText
  }
  return null
}

/** Converts any thrown value into a safe Vietnamese message for the UI. */
export function errorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Đã xảy ra lỗi không mong muốn. Vui lòng thử lại.'
  if (error.code === 'TIMEOUT_ERROR') {
    return 'Yêu cầu quá thời gian chờ. Máy chủ hoặc AI đang xử lý lâu hơn bình thường, vui lòng thử lại.'
  }
  if (error.code === 'ABORTED') {
    return 'Yêu cầu đã bị hủy.'
  }
  if (error.status === 429) {
    return error.retryAfter
      ? `Bạn thao tác quá nhanh hoặc đã hết hạn mức. Thử lại sau ${error.retryAfter} giây.`
      : 'Bạn thao tác quá nhanh hoặc đã hết hạn mức. Vui lòng thử lại sau.'
  }
  if (error.status >= 500) return 'Máy chủ đang gặp sự cố. Vui lòng thử lại sau.'

  const translated = translateKnownBackendMessage(error.message)
  if (translated) return translated

  if (error.status === 422) {
    const fields = Object.values(extractFieldErrors(error))
    if (fields[0]) return fields[0]
    return STATUS_MESSAGES[422] ?? 'Dữ liệu chưa hợp lệ. Vui lòng kiểm tra lại.'
  }

  return STATUS_MESSAGES[error.status] ?? 'Không thể xử lý yêu cầu. Vui lòng kiểm tra lại dữ liệu.'
}
