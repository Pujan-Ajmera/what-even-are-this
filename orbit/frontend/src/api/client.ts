/**
 * Thin REST client for the Orbit backend.
 * Base URL: VITE_API_BASE if set, otherwise http://localhost:8000.
 * When the frontend is served by the backend itself (/app), relative URLs are used.
 */

const fromEnv = import.meta.env.VITE_API_BASE;

function defaultBase(): string {
  if (fromEnv) return fromEnv.replace(/\/$/, '');
  if (typeof window !== 'undefined' && window.location.port === '8000') return '';
  return 'http://localhost:8000';
}

export const API_BASE = defaultBase();

export function wsUrl(path: string): string {
  const base = API_BASE || `${window.location.protocol}//${window.location.host}`;
  return base.replace(/^http/, 'ws') + path;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(API_BASE + path, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await res.text();
  let data: any = undefined;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!res.ok) {
    const detail = (data && (data.detail || data.error)) || text || res.statusText;
    throw new ApiError(typeof detail === 'string' ? detail : JSON.stringify(detail), res.status);
  }
  return data as T;
}

const get = <T>(p: string) => request<T>('GET', p);
const post = <T>(p: string, b?: unknown) => request<T>('POST', p, b);
const put = <T>(p: string, b?: unknown) => request<T>('PUT', p, b);
const patch = <T>(p: string, b?: unknown) => request<T>('PATCH', p, b);
const del = <T>(p: string) => request<T>('DELETE', p);

export const api = {
  health: () => get<any>('/api/health'),
  models: () => get<any>('/api/models'),
  tools: () => get<any[]>('/api/tools'),
  safety: () => get<any>('/api/safety'),
  ollamaStatus: () => get<any>('/api/ollama/status'),

  settings: () => get<any>('/api/settings'),
  saveSettings: (payload: unknown) => put<any>('/api/settings', payload),

  sessions: () => get<any[]>('/api/sessions'),
  createSession: (payload: {
    workspace: string;
    title?: string;
    model?: string;
    mode?: string;
    approval_mode?: string;
  }) => post<any>('/api/sessions', payload),
  session: (id: string) => get<any>(`/api/sessions/${id}`),
  updateSession: (id: string, payload: unknown) => patch<any>(`/api/sessions/${id}`, payload),
  deleteSession: (id: string) => del<any>(`/api/sessions/${id}`),
  messages: (id: string) => get<any[]>(`/api/sessions/${id}/messages`),
  stopSession: (id: string) => post<any>(`/api/sessions/${id}/stop`),
  exportSession: async (id: string): Promise<string> => {
    const res = await fetch(`${API_BASE}/api/sessions/${id}/export`);
    if (!res.ok) throw new ApiError('Export failed', res.status);
    return res.text();
  },

  changes: (id: string) => get<any>(`/api/sessions/${id}/changes`),
  diff: (id: string, changeId: number) => get<any>(`/api/sessions/${id}/diff/${changeId}`),
  revert: (id: string, changeId?: number) => post<any>(`/api/sessions/${id}/revert`, { change_id: changeId ?? null }),

  artifacts: (id: string) => get<any>(`/api/sessions/${id}/artifacts`),
  artifact: (id: string, name: string) => get<any>(`/api/sessions/${id}/artifacts/${name}`),
  saveArtifact: (id: string, name: string, content: string) =>
    put<any>(`/api/sessions/${id}/artifacts/${name}`, { name, content }),

  manager: () => get<any>('/api/manager'),

  validateWorkspace: (path: string) => post<any>('/api/workspace/validate', { path }),
  tree: (params: { session_id?: string; workspace?: string; path: string }) => {
    const q = new URLSearchParams();
    if (params.session_id) q.set('session_id', params.session_id);
    if (params.workspace) q.set('workspace', params.workspace);
    q.set('path', params.path);
    return get<any>(`/api/workspace/tree?${q.toString()}`);
  },
  readFile: (params: { session_id?: string; workspace?: string; path: string }) => {
    const q = new URLSearchParams();
    if (params.session_id) q.set('session_id', params.session_id);
    if (params.workspace) q.set('workspace', params.workspace);
    q.set('path', params.path);
    return get<any>(`/api/workspace/file?${q.toString()}`);
  },
  writeFile: (params: { session_id?: string; workspace?: string }, path: string, content: string) => {
    const q = new URLSearchParams();
    if (params.session_id) q.set('session_id', params.session_id);
    if (params.workspace) q.set('workspace', params.workspace);
    return put<any>(`/api/workspace/file?${q.toString()}`, { path, content });
  },
  createEntry: (params: { session_id?: string; workspace?: string }, path: string, isDir: boolean) => {
    const q = new URLSearchParams();
    if (params.session_id) q.set('session_id', params.session_id);
    if (params.workspace) q.set('workspace', params.workspace);
    return post<any>(`/api/workspace/create?${q.toString()}`, { path, is_dir: isDir });
  },
  renameEntry: (params: { session_id?: string; workspace?: string }, path: string, newPath: string) => {
    const q = new URLSearchParams();
    if (params.session_id) q.set('session_id', params.session_id);
    if (params.workspace) q.set('workspace', params.workspace);
    return post<any>(`/api/workspace/rename?${q.toString()}`, { path, new_path: newPath });
  },
  deleteEntry: (params: { session_id?: string; workspace?: string }, path: string, recursive: boolean) => {
    const q = new URLSearchParams();
    if (params.session_id) q.set('session_id', params.session_id);
    if (params.workspace) q.set('workspace', params.workspace);
    q.set('recursive', String(recursive));
    return post<any>(`/api/workspace/delete?${q.toString()}`, { path });
  },
  rawUrl: (params: { session_id?: string; workspace?: string }, path: string) => {
    const q = new URLSearchParams();
    if (params.session_id) q.set('session_id', params.session_id);
    if (params.workspace) q.set('workspace', params.workspace);
    q.set('path', path);
    return `${API_BASE}/api/workspace/raw?${q.toString()}`;
  },
  previewUrl: (params: { session_id?: string; workspace?: string }, path: string) => {
    const q = new URLSearchParams();
    if (params.session_id) q.set('session_id', params.session_id);
    if (params.workspace) q.set('workspace', params.workspace);
    q.set('path', path);
    return `${API_BASE}/api/workspace/preview?${q.toString()}`;
  },
};
