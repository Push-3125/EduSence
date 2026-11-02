import { ref } from 'vue'
import { defineStore } from 'pinia'

const STORAGE_KEY = 'edusense.appearance'

export interface AppearanceSettings {
  theme: 'light' | 'dark' | 'system'
  accent: 'violet' | 'sapphire' | 'emerald' | 'sunset' | 'rose'
  fontScale: 1 | 1.15 | 1.3
  font: 'Be Vietnam Pro' | 'Inter' | 'Roboto Mono'
  lineHeight: 'relaxed' | 'normal'
  reducedMotion: boolean
  warmTint: boolean
  highContrast: boolean
  zenFocus: boolean
}

export const DEFAULT_APPEARANCE: AppearanceSettings = {
  theme: 'system',
  accent: 'violet',
  fontScale: 1,
  font: 'Be Vietnam Pro',
  lineHeight: 'relaxed',
  reducedMotion: false,
  warmTint: false,
  highContrast: false,
  zenFocus: false,
}

function readStored(): AppearanceSettings {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    return raw ? { ...DEFAULT_APPEARANCE, ...JSON.parse(raw) } : { ...DEFAULT_APPEARANCE }
  } catch {
    return { ...DEFAULT_APPEARANCE }
  }
}

function prefersDark(): boolean {
  return typeof matchMedia === 'function' && matchMedia('(prefers-color-scheme: dark)').matches
}

export function applyAppearance(settings: AppearanceSettings): void {
  const root = document.documentElement
  const dark = settings.theme === 'dark' || (settings.theme === 'system' && prefersDark())
  root.dataset.theme = dark ? 'dark' : 'light'
  root.dataset.accent = settings.accent
  root.dataset.motion = settings.reducedMotion ? 'reduced' : 'full'
  root.dataset.warm = String(settings.warmTint)
  root.dataset.contrast = settings.highContrast ? 'high' : 'normal'
  root.style.setProperty('--app-font-scale', String(settings.fontScale))
  root.style.setProperty('--app-font', `'${settings.font}'`)
  root.style.setProperty('--app-line-height', settings.lineHeight === 'relaxed' ? '1.65' : '1.5')
}

// Display preferences have no backend endpoint, so they stay on this browser.
export const useAppearanceStore = defineStore('appearance', () => {
  const saved = ref<AppearanceSettings>(readStored())

  function preview(settings: AppearanceSettings): void {
    applyAppearance(settings)
  }

  function save(settings: AppearanceSettings): void {
    saved.value = { ...settings }
    applyAppearance(settings)
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(settings))
    } catch {
      // The choice still applies for this visit when storage is unavailable.
    }
  }

  function init(): void {
    applyAppearance(saved.value)
  }

  return { saved, preview, save, init }
})
