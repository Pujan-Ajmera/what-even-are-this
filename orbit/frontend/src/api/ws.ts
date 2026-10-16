/**
 * Agent WebSocket: one connection that receives every session's events.
 * Auto-reconnects with a small backoff and queues outgoing messages.
 */

export type EventHandler = (event: any) => void;
export type StatusHandler = (connected: boolean, detail?: string) => void;

export class AgentSocket {
  private ws: WebSocket | null = null;
  private handlers: EventHandler[] = [];
  private statusHandlers: StatusHandler[] = [];
  private queue: string[] = [];
  private retry = 0;
  private closedByUser = false;
  private url: string;

  constructor(url: string) {
    this.url = url;
  }

  onEvent(handler: EventHandler): () => void {
    this.handlers.push(handler);
    return () => {
      this.handlers = this.handlers.filter((h) => h !== handler);
    };
  }

  onStatus(handler: StatusHandler): () => void {
    this.statusHandlers.push(handler);
    return () => {
      this.statusHandlers = this.statusHandlers.filter((h) => h !== handler);
    };
  }

  connect(): void {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) return;
    this.closedByUser = false;
    try {
      this.ws = new WebSocket(this.url);
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.ws.onopen = () => {
      this.retry = 0;
      this.emitStatus(true);
      const pending = this.queue.splice(0);
      pending.forEach((msg) => this.ws?.send(msg));
    };
    this.ws.onmessage = (event) => {
      let parsed: any;
      try {
        parsed = JSON.parse(event.data);
      } catch {
        return;
      }
      this.handlers.forEach((h) => h(parsed));
    };
    this.ws.onclose = () => {
      this.emitStatus(false);
      if (!this.closedByUser) this.scheduleReconnect();
    };
    this.ws.onerror = () => {
      this.emitStatus(false, 'WebSocket error');
    };
  }

  private scheduleReconnect(): void {
    this.retry = Math.min(this.retry + 1, 10);
    const delay = Math.min(300 * this.retry, 4000);
    window.setTimeout(() => this.connect(), delay);
  }

  private emitStatus(connected: boolean, detail?: string): void {
    this.statusHandlers.forEach((h) => h(connected, detail));
  }

  send(payload: Record<string, unknown>): void {
    const text = JSON.stringify(payload);
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(text);
    } else {
      this.queue.push(text);
      this.connect();
    }
  }

  close(): void {
    this.closedByUser = true;
    this.ws?.close();
  }
}

let socket: AgentSocket | null = null;

export function resolveOrigin(): string {
  const base = import.meta.env.VITE_API_BASE?.replace(/\/$/, '');
  if (base) return base.replace(/^http/, 'ws');
  const { protocol, hostname, port } = window.location;
  const wsProto = protocol === 'https:' ? 'wss' : 'ws';
  // Dev server (5173) proxies /ws to the backend; the backend port is same-origin.
  if (port === '5173' || port === '8000') return `${wsProto}://${window.location.host}`;
  // Anything else (e.g. `vite preview`) talks to the backend directly.
  return `${wsProto}://${hostname}:8000`;
}

export function terminalWsUrl(): string {
  return `${resolveOrigin()}/ws/terminal`;
}

export function getAgentSocket(): AgentSocket {
  if (!socket) {
    socket = new AgentSocket(`${resolveOrigin()}/ws/agent`);
  }
  return socket;
}
