import { getApiBaseUrl } from '../lib/env';
import { tokenStorage } from './tokenStorage';

export async function downloadAuthenticatedBlob(
  path: string,
  fallbackFilename: string
): Promise<void> {
  const baseUrl = getApiBaseUrl().replace(/\/$/, '');
  const token = tokenStorage.getAccessToken();
  const res = await fetch(`${baseUrl}${path}`, {
    method: 'GET',
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  if (!res.ok) {
    throw new Error(`Không thể xuất tệp (HTTP ${res.status}). Vui lòng thử lại.`);
  }
  const blob = await res.blob();
  const disposition = res.headers.get('content-disposition') || '';
  const match = disposition.match(/filename="?([^";]+)"?/i);
  const filename = match?.[1] || fallbackFilename;

  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}
