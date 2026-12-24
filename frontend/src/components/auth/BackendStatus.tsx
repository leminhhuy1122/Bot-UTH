import { useSyncExternalStore } from 'react';
import { backendState, ensureBackendReady, subscribeBackend } from '../../services/backendStatus';

export function BackendStatus() {
  const state = useSyncExternalStore(subscribeBackend, backendState);
  const ready = state === 'ready';
  const failed = state === 'unavailable';
  return (
    <div role="status" aria-live="polite" className="mb-4 flex items-center gap-2 text-xs text-slate-600">
      <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${ready ? 'bg-emerald-600' : failed ? 'bg-red-600' : 'bg-amber-500 motion-safe:animate-pulse'}`} />
      <span>{ready ? 'Máy chủ đã sẵn sàng' : failed ? 'Chưa kết nối được máy chủ.' : 'Đang kết nối máy chủ. Lần đầu có thể mất hơn một phút.'}</span>
      {failed && <button type="button" className="font-semibold text-teal-800 underline" onClick={() => void ensureBackendReady(true)}>Thử lại</button>}
    </div>
  );
}
