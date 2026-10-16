import { useEffect, useRef, useState } from 'react';
import { FitAddon } from '@xterm/addon-fit';
import { WebLinksAddon } from '@xterm/addon-web-links';
import { Terminal } from '@xterm/xterm';
import { terminalWsUrl } from '../api/ws';
import { useStore } from '../store/useStore';

export default function TerminalPanel() {
  const workspace = useStore((s) => s.workspace);
  const theme = useStore((s) => s.theme);
  const hostRef = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState('connecting...');
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    if (!workspace) {
      setStatus('no workspace');
      return;
    }

    const term = new Terminal({
      fontSize: 12.5,
      fontFamily: 'ui-monospace, Consolas, Menlo, monospace',
      cursorBlink: true,
      convertEol: false,
      theme:
        theme === 'dark'
          ? { background: '#0f131a', foreground: '#c9d3e3', cursor: '#4c8dff', selectionBackground: '#264f78' }
          : { background: '#ffffff', foreground: '#1e293b', cursor: '#2b6cf6' },
    });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.loadAddon(new WebLinksAddon());
    term.open(host);
    try {
      fit.fit();
    } catch {
      /* host not laid out yet */
    }

    const ws = new WebSocket(terminalWsUrl());
    let alive = true;
    let disposed = false;

    ws.onopen = () => {
      ws.send(JSON.stringify({ type: 'start', workspace, cols: term.cols, rows: term.rows }));
    };
    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === 'output') term.write(msg.data);
        else if (msg.type === 'started') {
          setStatus(`${msg.backend} shell in ${msg.cwd}`);
        } else if (msg.type === 'error') {
          setStatus('error');
          term.writeln(`\r\n[orbit] ${msg.message}\r\n`);
        } else if (msg.type === 'stopped') {
          setStatus('stopped');
          term.writeln('\r\n[orbit] shell closed. Click Restart.\r\n');
        }
      } catch {
        /* ignore malformed frames */
      }
    };
    ws.onclose = () => {
      if (alive) setStatus('disconnected');
    };
    ws.onerror = () => setStatus('connection error');

    const dataSub = term.onData((data) => {
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'input', data }));
    });

    const resize = () => {
      if (disposed || !host.clientWidth || !host.clientHeight) return;
      try {
        fit.fit();
      } catch {
        return;
      }
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: 'resize', cols: term.cols, rows: term.rows }));
      }
    };
    const observer = new ResizeObserver(() => window.requestAnimationFrame(resize));
    observer.observe(host);
    const timer = window.setTimeout(resize, 120);

    return () => {
      disposed = true;
      alive = false;
      window.clearTimeout(timer);
      observer.disconnect();
      dataSub.dispose();
      ws.close();
      term.dispose();
    };
  }, [workspace, theme, nonce]);

  return (
    <div className="flex h-full min-h-0 flex-col bg-ink-850">
      <div className="flex items-center gap-2 border-b border-ink-700 px-2 py-1 text-[11px] text-ink-300">
        <span className="truncate" title={status}>
          {status}
        </span>
        <button className="btn btn-ghost ml-auto px-1.5 py-0.5 text-[11px]" onClick={() => setNonce((n) => n + 1)}>
          Restart shell
        </button>
      </div>
      <div ref={hostRef} className="min-h-0 flex-1 overflow-hidden px-1 py-1" />
    </div>
  );
}
