export function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000';
  return raw.endsWith('/') ? raw.slice(0, -1) : raw;
}

export function isMockEnabled(): boolean {
  // If not explicitly set to false, default to true for development/preview reliability
  const envVal = import.meta.env.VITE_USE_MOCK;
  if (envVal === undefined || envVal === null || envVal === '') {
    return true;
  }
  return String(envVal).toLowerCase() === 'true';
}
