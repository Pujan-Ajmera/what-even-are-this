/**
 * Preview tab: an iframe for a running dev server (http://localhost:3000) or a
 * static HTML file from the workspace (served by the backend's preview route).
 */

import { useState } from 'react';
import { ExternalLink, RotateCw } from 'lucide-react';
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

  const modeButton = (id: 'url' | 'file', label: string) => (
    <button
      className={`h-6 rounded-[5px] px-2 text-2xs font-medium outline-none transition-colors duration-150 ${
        mode === id ? 'bg-panel text-fg' : 'text-muted hover:text-fg'
      }`}
      onClick={() => setMode(id)}
    >
      {label}
    </button>
  );

  return (
    <div className="flex h-full min-h-0 flex-col bg-panel">
      <div className="flex h-9 shrink-0 flex-wrap items-center gap-1.5 border-b border-line px-3">
        <div className="flex h-7 items-center gap-0.5 rounded-md bg-raised p-0.5">
          {modeButton('url', 'URL')}
          {modeButton('file', 'Workspace file')}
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
        <button className="btn btn-secondary" onClick={go}>
          Go
        </button>
        <button className="icon-btn" onClick={reload} title="Reload the frame">
          <RotateCw size={16} strokeWidth={1.5} />
        </button>
        <button className="icon-btn" onClick={() => window.open(src, '_blank', 'noopener')} title="Open in a new browser tab">
          <ExternalLink size={16} strokeWidth={1.5} />
        </button>
      </div>

      {!workspace && mode === 'file' && <div className="px-3 py-1 text-2xs text-warn">Open a workspace first to preview its files.</div>}

      <div className="min-h-0 flex-1 bg-app">
        <iframe
          key={nonce}
          title="preview"
          src={src}
          className="h-full w-full border-0 bg-white"
          sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-modals"
        />
      </div>
      <div className="border-t border-line px-3 py-1 text-2xs text-muted">
        Dev servers need iframe-friendly headers. Static HTML files load through the backend.
      </div>
    </div>
  );
}
