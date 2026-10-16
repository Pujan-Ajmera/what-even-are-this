/**
 * Preview tab: an iframe for a running dev server (http://localhost:3000) or a
 * static HTML file from the workspace (served by the backend's preview route).
 */

import { useState } from 'react';
import { api } from '../api/client';
import { useStore } from '../store/useStore';

export default function PreviewPanel() {
  const workspace = useStore((s) => s.workspace);
  const activeSessionId = useStore((s) => s.activeSessionId);
  const [mode, setMode] = useState<'url' | 'file'>('url');
  const [urlInput, setUrlInput] = useState('http://localhost:3000');
  const [fileInput, setFileInput] = useState('index.html');
  const [src, setSrc] = useState('http://localhost:3000');
  const [nonce, setNonce] = useState(0);

  const go = () => {
    if (mode === 'url') {
      const value = urlInput.trim();
      if (!value) return;
      setSrc(/^https?:\/\//.test(value) ? value : `http://${value}`);
    } else {
      const value = fileInput.trim();
      if (!value) return;
      setSrc(api.previewUrl({ session_id: activeSessionId || undefined }, value));
    }
  };

  const reload = () => setNonce((n) => n + 1);

  return (
    <div className="flex h-full min-h-0 flex-col bg-ink-850">
      <div className="flex flex-wrap items-center gap-1.5 border-b border-ink-700 px-2 py-1.5">
        <div className="flex overflow-hidden rounded-md border border-ink-500">
          <button
            className={`px-2 py-1 text-[11px] ${mode === 'url' ? 'bg-accent-soft text-white' : 'bg-ink-700 text-ink-300'}`}
            onClick={() => setMode('url')}
          >
            URL
          </button>
          <button
            className={`px-2 py-1 text-[11px] ${mode === 'file' ? 'bg-accent-soft text-white' : 'bg-ink-700 text-ink-300'}`}
            onClick={() => setMode('file')}
          >
            Workspace file
          </button>
        </div>
        {mode === 'url' ? (
          <input
            className="input min-w-[200px] flex-1"
            value={urlInput}
            spellCheck={false}
            placeholder="http://localhost:3000"
            onChange={(e) => setUrlInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && go()}
          />
        ) : (
          <input
            className="input min-w-[200px] flex-1"
            value={fileInput}
            spellCheck={false}
            placeholder="index.html"
            onChange={(e) => setFileInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && go()}
          />
        )}
        <button className="btn" onClick={go}>
          Go
        </button>
        <button className="btn" onClick={reload} title="Reload the frame">
          Reload
        </button>
        <button className="btn btn-ghost" onClick={() => window.open(src, '_blank', 'noopener')} title="Open in a new browser tab">
          Open
        </button>
      </div>

      {!workspace && mode === 'file' && (
        <div className="px-3 py-1 text-[11px] text-warn">Open a workspace first to preview its files.</div>
      )}

      <div className="min-h-0 flex-1 bg-ink-900">
        <iframe
          key={nonce}
          title="preview"
          src={src}
          className="h-full w-full border-0 bg-white"
          sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-modals"
        />
      </div>
      <div className="border-t border-ink-700 px-2 py-0.5 text-[10px] text-ink-400">
        Dev servers need CORS/iframe-friendly headers. Static HTML files are loaded through the backend.
      </div>
    </div>
  );
}
