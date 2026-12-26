// Production uses the same-origin /api rewrite, even if a legacy build variable exists.
const RAW_BASE_URL = import.meta.env.PROD
  ? ''
  : (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/$/, '');

export function apiUrl(endpoint: string): string {
  const cleanEndpoint = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;
  return `${RAW_BASE_URL}${cleanEndpoint}`;
}

export const API_BASE_URL = RAW_BASE_URL;
