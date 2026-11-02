/** Builds CSV text; a leading formula character is neutralised to prevent spreadsheet injection. */
export function toCsv(rows: (string | number | boolean | null | undefined)[][]): string {
  return rows
    .map((row) =>
      row
        .map((cell) => {
          const text = String(cell ?? '')
          const safe = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text
          return `"${safe.replace(/"/g, '""')}"`
        })
        .join(','),
    )
    .join('\r\n')
}

export function downloadCsv(fileName: string, rows: Parameters<typeof toCsv>[0]): void {
  const blob = new Blob([`﻿${toCsv(rows)}`], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  link.click()
  URL.revokeObjectURL(url)
}
