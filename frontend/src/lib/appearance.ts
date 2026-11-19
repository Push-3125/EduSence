export type ThemeMode = 'light' | 'dark' | 'system';
export type DensityMode = 'comfortable' | 'compact';
export type FontSizeMode = 'small' | 'medium' | 'large';

export interface AppearanceSettings {
  theme: ThemeMode;
  density: DensityMode;
  fontSize: FontSizeMode;
}

const APPEARANCE_STORAGE_KEY = 'edusense_appearance';

export const DEFAULT_APPEARANCE: AppearanceSettings = {
  theme: 'light',
  density: 'comfortable',
  fontSize: 'medium',
};

const FONT_SIZE_MAP: Record<FontSizeMode, string> = {
  small: '13px',
  medium: '14px',
  large: '16px',
};

export function loadAppearance(): AppearanceSettings {
  if (typeof window === 'undefined') return DEFAULT_APPEARANCE;
  try {
    const raw = window.localStorage.getItem(APPEARANCE_STORAGE_KEY);
    if (!raw) return DEFAULT_APPEARANCE;
    const parsed = JSON.parse(raw) as Partial<AppearanceSettings>;
    return {
      theme: parsed.theme === 'dark' || parsed.theme === 'system' ? parsed.theme : 'light',
      density: parsed.density === 'compact' ? 'compact' : 'comfortable',
      fontSize:
        parsed.fontSize === 'small' || parsed.fontSize === 'large' ? parsed.fontSize : 'medium',
    };
  } catch {
    return DEFAULT_APPEARANCE;
  }
}

export function applyAppearance(settings: AppearanceSettings): void {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;

  const isDark =
    settings.theme === 'dark' ||
    (settings.theme === 'system' &&
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-color-scheme: dark)').matches);

  root.classList.toggle('dark', isDark);
  root.style.fontSize = FONT_SIZE_MAP[settings.fontSize] || FONT_SIZE_MAP.medium;
  root.dataset.density = settings.density;
}

export function saveAppearance(settings: AppearanceSettings): void {
  applyAppearance(settings);
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(APPEARANCE_STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // ignore storage quota errors
  }
}

let mediaListenerRegistered = false;

export function initAppearance(): void {
  applyAppearance(loadAppearance());
  if (typeof window === 'undefined' || mediaListenerRegistered) return;
  mediaListenerRegistered = true;
  const mq = window.matchMedia('(prefers-color-scheme: dark)');
  mq.addEventListener('change', () => {
    const current = loadAppearance();
    if (current.theme === 'system') {
      applyAppearance(current);
    }
  });
}
