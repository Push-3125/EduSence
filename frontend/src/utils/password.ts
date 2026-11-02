export interface PasswordRule {
  label: string
  passed: boolean
}

// Mirrors validate_password_strength in backend/app/core/security.py.
export function passwordRules(password: string): PasswordRule[] {
  return [
    { label: 'Tối thiểu 8 ký tự', passed: password.length >= 8 },
    { label: 'Có chữ hoa & chữ thường', passed: /[a-zà-ỹ]/.test(password) && /[A-ZÀ-Ỹ]/.test(password) },
    { label: 'Có ít nhất 1 chữ số', passed: /\d/.test(password) },
    { label: 'Có ký tự đặc biệt (@, #, $)', passed: /[^\p{L}\p{N}\s]/u.test(password) },
  ]
}

export function isStrongPassword(password: string): boolean {
  return passwordRules(password).every((rule) => rule.passed)
}
