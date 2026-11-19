export function getApiBaseUrl(): string {
  const envVal = import.meta.env.VITE_API_BASE_URL;
  // When VITE_API_BASE_URL is explicitly set to "" (e.g. Docker Nginx reverse proxy),
  // return "" so requests go to same-origin relative paths (/api/v1/...).
  const raw = envVal === undefined ? 'http://localhost:8000' : String(envVal).trim();
  return raw.replace(/\/+$/, '');
}

export function isMockEnabled(): boolean {
  // If not explicitly set to false, default to true for development/preview reliability
  const envVal = import.meta.env.VITE_USE_MOCK;
  if (envVal === undefined || envVal === null || envVal === '') {
    return true;
  }
  return String(envVal).toLowerCase() === 'true';
}
