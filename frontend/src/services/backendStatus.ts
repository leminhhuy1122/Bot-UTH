import { apiUrl } from '../config/apiConfig';

type State = 'connecting' | 'ready' | 'unavailable';
let state: State = 'connecting';
let readyAt = 0;
let inFlight: Promise<boolean> | undefined;
const listeners = new Set<() => void>();
export const backendState = () => state;
export function subscribeBackend(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

function publish(next: State) {
  state = next;
  readyAt = next === 'ready' ? Date.now() : 0;
  listeners.forEach(listener => listener());
}

export const temporaryFailure = (code: number) => [408, 502, 503, 504].includes(code);

export async function timedFetch(path: string, init: RequestInit, timeout: number) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(apiUrl(path), { ...init, cache: 'no-store', signal: controller.signal });
    const data = response.headers.get('content-type')?.includes('application/json')
      ? await response.json() : null;
    return { response, data };
  } finally {
    window.clearTimeout(timer);
  }
}

async function probe() {
  // A cold instance can take over a minute. Keep one bounded sequence per tab.
  const deadline = Date.now() + 95_000;
  for (let attempt = 0; Date.now() < deadline; attempt++) {
    try {
      const { response, data } = await timedFetch('/api/health', {}, Math.min(15_000, deadline - Date.now()));
      if (response.ok && data?.status === 'healthy') {
        publish('ready');
        return true;
      }
      if (!response.ok && !temporaryFailure(response.status)) break;
    } catch {
      // A gateway can close the connection or return HTML while waking up.
    }
    const delay = Math.min(1000 * 2 ** attempt, 8000, deadline - Date.now());
    if (delay > 0) await new Promise(resolve => window.setTimeout(resolve, delay));
  }
  publish('unavailable');
  return false;
}

export function ensureBackendReady(force = false) {
  if (inFlight) return inFlight;
  if (!force && state === 'ready' && Date.now() - readyAt < 60_000) return Promise.resolve(true);
  publish('connecting');
  inFlight = probe().finally(() => { inFlight = undefined; });
  return inFlight;
}
