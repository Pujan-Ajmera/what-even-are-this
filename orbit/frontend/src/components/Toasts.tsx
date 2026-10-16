/** Transient notifications, stacked bottom-right. */

import { useStore } from '../store/useStore';

const TONE: Record<string, string> = {
  info: 'border-ink-500 bg-ink-750 text-ink-100',
  ok: 'border-ok/50 bg-ink-750 text-ink-50',
  error: 'border-bad/60 bg-red-950/80 text-red-100',
};

export default function Toasts() {
  const toasts = useStore((s) => s.toasts);
  const dismissToast = useStore((s) => s.dismissToast);

  if (toasts.length === 0) return null;

  return (
    <div className="pointer-events-none fixed bottom-3 right-3 z-50 flex w-80 flex-col gap-2">
      {toasts.map((toast) => (
        <button
          key={toast.id}
          className={`pointer-events-auto animate-fade-in rounded-md border px-3 py-2 text-left text-[12px] shadow-lg ${TONE[toast.tone] || TONE.info}`}
          onClick={() => dismissToast(toast.id)}
          title="Dismiss"
        >
          <span className={`mr-1.5 inline-block h-1.5 w-1.5 rounded-full align-middle ${toast.tone === 'error' ? 'bg-bad' : toast.tone === 'ok' ? 'bg-ok' : 'bg-accent'}`} />
          {toast.text}
        </button>
      ))}
    </div>
  );
}
