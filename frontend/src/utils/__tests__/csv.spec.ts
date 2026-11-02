import { describe, expect, it } from 'vitest'

import { validateUpload } from '../documents'
import { toCsv } from '../csv'

describe('toCsv', () => {
  it('quotes cells and escapes quotes', () => {
    expect(toCsv([['a"b', 1], [null, true]])).toBe('"a""b","1"\r\n"","true"')
  })

  it.each(['=SUM(A1)', '+1', '-1', '@cmd'])('neutralises the formula %s', (value) => {
    expect(toCsv([[value]])).toBe(`"'${value}"`)
  })
})

describe('validateUpload', () => {
  it('accepts supported files case-insensitively', () => {
    expect(validateUpload({ name: 'Slide.PDF', size: 1024 })).toBeNull()
  })

  it('rejects unsupported types', () => {
    expect(validateUpload({ name: 'virus.exe', size: 1024 })).toContain('Chỉ hỗ trợ')
  })

  it('rejects a double extension that ends in an unsupported type', () => {
    expect(validateUpload({ name: 'notes.pdf.exe', size: 1024 })).toContain('Chỉ hỗ trợ')
  })

  it('rejects files over 20MB and empty files', () => {
    expect(validateUpload({ name: 'a.pdf', size: 20 * 1024 * 1024 + 1 })).toContain('20MB')
    expect(validateUpload({ name: 'a.pdf', size: 0 })).toContain('trống')
  })
})
