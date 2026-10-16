/** Transient notifications, stacked bottom-right. */

import { useStore } from '../store/useStore';

const TONE: Record<string, string> = {
  info: 'border-l-line',
  ok: 'border-l-add',
  error: 'border-l-del',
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
          className={`animate-pop-in pointer-events-auto rounded-panel border-l-[3px] bg-raised px-3 py-2 text-left text-xs text-fg shadow-popover ${
            TONE[toast.tone] || TONE.info
          }`}
          onClick={() => dismissToast(toast.id)}
          title="Dismiss"
        >
          {toast.text}
        </button>
      ))}
    </div>
  );
}
