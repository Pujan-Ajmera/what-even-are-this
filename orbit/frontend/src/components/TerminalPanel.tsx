import { useEffect, useRef, useState } from 'react';
import { FitAddon } from '@xterm/addon-fit';
import { WebLinksAddon } from '@xterm/addon-web-links';
import { Terminal } from '@xterm/xterm';
import { RotateCw } from 'lucide-react';
import { terminalWsUrl } from '../api/ws';
import { useStore } from '../store/useStore';

const MONO = '"JetBrains Mono Variable", "JetBrains Mono", ui-monospace, Consolas, monospace';

/** xterm palettes harmonised with the app tokens (no default bright primaries). */
function terminalTheme(theme: 'dark' | 'light') {
  if (theme === 'light') {
    return {
      background: '#F0F0F8',
      foreground: '#171A36',
      cursor: '#12B8A0',
      cursorAccent: '#F0F0F8',
      selectionBackground: '#6B4DFF4D',
      black: '#4B5070',
      red: '#D93A55',
      green: '#1F9D63',
      yellow: '#B7791F',
      blue: '#2B7FD1',
      magenta: '#C1388A',
      cyan: '#12A08B',
      white: '#E7E9F6',
      brightBlack: '#8A8FB5',
      brightRed: '#E4506A',
      brightGreen: '#25B373',
      brightYellow: '#C98A2A',
      brightBlue: '#3D90E0',
      brightMagenta: '#D9559D',
      brightCyan: '#1BB8A2',
      brightWhite: '#171A36',
    };
  }
  return {
    background: '#0A0C1A',
    foreground: '#E7E9F6',
    cursor: '#3DE0C5',
    cursorAccent: '#0A0C1A',
    selectionBackground: '#7C5CFF4D',
    black: '#2A2F58',
    red: '#FF6B80',
    green: '#5BD99A',
    yellow: '#FFC561',
    blue: '#6CB6FF',
    magenta: '#FF6BC1',
    cyan: '#3DE0C5',
    white: '#E7E9F6',
    brightBlack: '#5C6290',
    brightRed: '#FF8A99',
    brightGreen: '#7FE3B4',
    brightYellow: '#FFD68A',
    brightBlue: '#95CAFF',
    brightMagenta: '#FF93D3',
    brightCyan: '#6FEBD5',
    brightWhite: '#FFFFFF',
  };
}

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
      fontSize: 13,
      lineHeight: 1.2,
      fontFamily: MONO,
      letterSpacing: 0.2,
      cursorBlink: true,
      convertEol: false,
      theme: terminalTheme(theme),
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
    <div className="flex h-full min-h-0 flex-col bg-stage">
      <div className="flex h-8 shrink-0 items-center gap-2 border-b border-line px-3 text-2xs text-muted">
        <span className="truncate" title={status}>
          {status}
        </span>
        <button className="icon-btn ml-auto" onClick={() => setNonce((n) => n + 1)} title="Restart shell">
          <RotateCw size={16} strokeWidth={1.5} />
        </button>
      </div>
      <div ref={hostRef} className="min-h-0 flex-1 overflow-hidden px-2 py-1.5" />
    </div>
  );
}
