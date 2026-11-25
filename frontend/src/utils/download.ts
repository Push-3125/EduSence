/** Saves text generated in the browser as a file. */
export function downloadText(fileName: string, content: string, type = 'text/plain;charset=utf-8'): void {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  link.click();
  URL.revokeObjectURL(url);
}

/** Extracts UTF-8 (RFC 5987) or ASCII filename from a Content-Disposition HTTP header. */
export function parseFilenameFromContentDisposition(
  headerValue: string | null | undefined,
  fallbackName: string,
): string {
  if (!headerValue) return fallbackName;

  // Prefer RFC 5987 filename*=UTF-8''...
  const utf8Match = headerValue.match(/filename\*\s*=\s*(?:UTF-8|utf-8)''([^;\r\n]+)/);
  if (utf8Match && utf8Match[1]) {
    try {
      const decoded = decodeURIComponent(utf8Match[1].trim().replace(/^["']|["']$/g, ''));
      if (decoded) return decoded;
    } catch {
      // Fall through to standard filename="..."
    }
  }

  const asciiMatch = headerValue.match(/filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;\s]+)/i);
  const rawName = asciiMatch?.[1] ?? asciiMatch?.[2];
  if (rawName && rawName.trim()) {
    return rawName.trim().replace(/^["']|["']$/g, '');
  }

  return fallbackName;
}

/** Triggers a browser download for a binary Blob (PDF / DOCX). */
export function downloadBlob(blob: Blob, fileName: string): void {
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
