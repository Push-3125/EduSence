// Mirrors MAX_FILE_SIZE_BYTES and ALLOWED_EXTENSIONS in backend/app/services/document_service.py.
export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.png', '.jpg', '.jpeg', '.webp']

/** Returns a message when the file cannot be uploaded; the backend validates again. */
export function validateUpload(file: { name: string; size: number }): string | null {
  const name = file.name.toLowerCase()
  if (!ALLOWED_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return 'Chỉ hỗ trợ tệp PDF, DOCX, PNG, JPG hoặc WEBP.'
  }
  if (file.size > MAX_UPLOAD_BYTES) return 'Tệp vượt quá dung lượng tối đa 20MB.'
  if (file.size === 0) return 'Tệp đang trống.'
  return null
}
