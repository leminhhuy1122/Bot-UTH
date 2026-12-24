import { StudentProfile } from '../types/uth';
import { ensureBackendReady, temporaryFailure, timedFetch } from './backendStatus';
import { apiUrl } from '../config/apiConfig';

export interface AuthResponse {
  success: boolean;
  token?: string;
  user?: {
    id: string;
    username: string;
    role: 'guest' | 'student' | 'admin';
    email?: string;
  };
  student?: StudentProfile;
}

const unavailable = 'Máy chủ tạm thời chưa sẵn sàng. Vui lòng thử lại sau.';

async function authenticate(path: string, body: object) {
  // Only these authentication routes are retried, once, after a fresh readiness check.
  for (let attempt = 0; attempt < 2; attempt++) {
    if (!await ensureBackendReady(attempt > 0)) throw new Error(unavailable);
    let result: Awaited<ReturnType<typeof timedFetch>>;
    try {
      result = await timedFetch(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }, 25_000);
    } catch {
      continue;
    }
    const { response, data } = result;
    if (temporaryFailure(response.status)) continue;
    if (response.status === 429) throw new Error('Bạn đã thử quá nhiều lần. Vui lòng đợi rồi thử lại.');
    if (!response.ok) {
      if (response.status >= 500) throw new Error(unavailable);
      throw new Error(typeof data?.detail === 'string' ? data.detail : 'Vui lòng kiểm tra lại thông tin đăng nhập.');
    }
    if (!data?.success || !data.token) throw new Error('Máy chủ chưa xác nhận đăng nhập. Vui lòng thử lại.');
    localStorage.setItem('uth_jwt_token', data.token);
    return data;
  }
  throw new Error('Kết nối bị gián đoạn. Vui lòng kiểm tra mạng và thử lại.');
}

export function loginApi(username: string, password?: string): Promise<AuthResponse> {
  return authenticate('/api/v1/auth/login', { username, password });
}

export function quickLoginApi(role: 'student' | 'admin' = 'student'): Promise<AuthResponse> {
  return authenticate('/api/v1/auth/quick-login', { role });
}

export function verifyParentApi(mssv: string, birthDate: string) {
  return authenticate('/api/v1/parent/verify', { mssv, birthDate });
}

export async function logoutApi(): Promise<void> {
  try {
    await fetch(apiUrl('/api/v1/auth/logout'), { method: 'POST' });
  } catch (e) {
    console.warn('Lỗi logout API:', e);
  } finally {
    localStorage.removeItem('uth_jwt_token');
  }
}

