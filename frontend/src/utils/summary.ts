export interface SummaryBlock {
  kind: 'heading' | 'bullet' | 'text'
  text: string
}

/** Splits AI summary text into blocks that the UI renders as plain text, never as HTML. */
export function parseSummary(content: string): SummaryBlock[] {
  return content
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line): SummaryBlock => {
      const text = line.replace(/\*\*/g, '')
      if (/^#{1,6}\s/.test(text)) return { kind: 'heading', text: text.replace(/^#+\s*/, '') }
      if (/^[-*•]\s/.test(text)) return { kind: 'bullet', text: text.replace(/^[-*•]\s*/, '') }
      return { kind: 'text', text }
    })
}
