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
  413: 'Tệp vượt quá dung lượng cho phép.',
  422: 'Dữ liệu chưa hợp lệ. Vui lòng kiểm tra lại.',
}

/** Converts any thrown value into a safe Vietnamese message for the UI. */
export function errorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Đã xảy ra lỗi không mong muốn. Vui lòng thử lại.'
  if (error.status === 429) {
    return error.retryAfter
      ? `Bạn thao tác quá nhanh hoặc đã hết hạn mức. Thử lại sau ${error.retryAfter} giây.`
      : 'Bạn thao tác quá nhanh hoặc đã hết hạn mức. Vui lòng thử lại sau.'
  }
  if (error.status >= 500) return 'Máy chủ đang gặp sự cố. Vui lòng thử lại sau.'
  return STATUS_MESSAGES[error.status] ?? error.message
}
