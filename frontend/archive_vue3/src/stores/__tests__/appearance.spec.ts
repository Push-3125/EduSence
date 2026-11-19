import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import { DEFAULT_APPEARANCE, useAppearanceStore } from '../appearance'

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
})

describe('appearance store', () => {
  it('applies saved settings to the document', () => {
    useAppearanceStore().save({ ...DEFAULT_APPEARANCE, theme: 'dark', accent: 'rose' })

    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(document.documentElement.dataset.accent).toBe('rose')
  })

  it('restores settings after a reload', () => {
    useAppearanceStore().save({ ...DEFAULT_APPEARANCE, fontScale: 1.3 })

    setActivePinia(createPinia())

    expect(useAppearanceStore().saved.fontScale).toBe(1.3)
  })

  it('does not persist a preview', () => {
    useAppearanceStore().preview({ ...DEFAULT_APPEARANCE, accent: 'sunset' })

    setActivePinia(createPinia())

    expect(useAppearanceStore().saved.accent).toBe('violet')
  })

  it('falls back to defaults when stored data is corrupt', () => {
    localStorage.setItem('edusense.appearance', '{broken')

    expect(useAppearanceStore().saved).toEqual(DEFAULT_APPEARANCE)
  })
})
