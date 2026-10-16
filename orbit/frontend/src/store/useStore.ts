/**
 * Global application state (zustand).
 *
 * Everything the UI needs lives here: sessions, the chat transcript, file tabs,
 * approvals, artifacts, changes and settings. Agent WebSocket events are folded
 * into this state by `handleEvent`.
 */

import { create } from 'zustand';
import { api } from '../api/client';
import { getAgentSocket } from '../api/ws';
import { applyTheme, initialTheme, rememberTheme, type Theme } from '../theme';
import type {
  ApprovalRequest,
  Artifact,
  AttachedFile,
  BottomTab,
  ChatItem,
  ChangeEntry,
  ChangesResponse,
  Health,
  ManagerResponse,
  Message,
  ModelInfo,
  OpenTab,
  QuestionRequest,
  RightTab,
  Session,
  Settings,
  Task,
  ToolInfo,
  TreeNode,
  ViewName,
} from '../types';

const uid = () => Math.random().toString(36).slice(2, 10);

// `init()` wires up the shared WebSocket. React StrictMode mounts effects twice
// in development, which would otherwise register duplicate event handlers and
// render every event (and token) twice. Boot exactly once.
let booted = false;

export interface Toast {
  id: string;
  text: string;
  tone: 'info' | 'error' | 'ok';
}

interface State {
  // connection / meta
  connected: boolean;
  health: Health | null;
  models: ModelInfo[];
  modelsError: string;
  modelNotice: string;
  resolvedDefault: string;
  tools: ToolInfo[];
  settings: Settings | null;

  // ui
  theme: Theme;
  view: ViewName;
  bottomTab: BottomTab;
  bottomVisible: boolean;
  rightTab: RightTab;
  commandPaletteOpen: boolean;
  settingsOpen: boolean;
  sidebarOpen: boolean;

  // workspace + sessions
  workspace: string;
  sessions: Session[];
  activeSessionId: string | null;
  manager: ManagerResponse | null;

  // chat
  chat: ChatItem[];
  runStatus: string;
  running: boolean;
  pendingApproval: ApprovalRequest | null;
  pendingQuestion: QuestionRequest | null;
  step: number;
  maxSteps: number;
  usage: { tokensPerSecond?: number | null; elapsedMs?: number; contextTokens?: number; numCtx?: number };

  // files
  tree: Record<string, TreeNode[]>;
  expanded: string[];
  tabs: OpenTab[];
  activeTab: string | null;
  attachments: AttachedFile[];
  fileRefreshKey: number;

  // artifacts / changes
  tasks: Task[];
  artifacts: Artifact[];
  changes: ChangesResponse | null;
  previewUrl: string;
  previewInput: string;
  agentOutput: string[];

  toasts: Toast[];

  // actions
  init: () => Promise<void>;
  refreshModels: () => Promise<void>;
  loadHealth: () => Promise<void>;
  loadSettings: () => Promise<void>;
  saveSettings: (payload: Settings) => Promise<void>;
  loadTools: () => Promise<void>;

  setTheme: (theme: Theme) => void;
  setView: (view: ViewName) => void;
  setBottomTab: (tab: BottomTab) => void;
  setBottomVisible: (visible: boolean) => void;
  setRightTab: (tab: RightTab) => void;
  setCommandPalette: (open: boolean) => void;
  setSettingsOpen: (open: boolean) => void;
  setSidebarOpen: (open: boolean) => void;
  toast: (text: string, tone?: Toast['tone']) => void;
  dismissToast: (id: string) => void;

  setWorkspace: (path: string) => void;
  loadSessions: () => Promise<void>;
  createSession: (opts?: { workspace?: string; model?: string; title?: string }) => Promise<Session | null>;
  selectSession: (id: string) => Promise<void>;
  updateSession: (id: string, patch: Partial<Session>) => Promise<void>;
  deleteSession: (id: string) => Promise<void>;
  exportSession: () => Promise<void>;
  loadManager: () => Promise<void>;

  loadMessages: (sessionId: string) => Promise<void>;
  sendGoal: (goal: string) => void;
  stopRun: () => void;
  setApprovalMode: (mode: Session['approval_mode']) => Promise<void>;
  setMode: (mode: Session['mode']) => Promise<void>;
  setModel: (model: string) => Promise<void>;

  respondApproval: (decision: 'approve' | 'reject' | 'approve_always', comment?: string) => void;
  respondQuestion: (answer: string) => void;

  loadTree: (path: string, force?: boolean) => Promise<void>;
  toggleExpand: (path: string) => void;
  openFile: (path: string) => Promise<void>;
  closeTab: (path: string) => void;
  setTabContent: (path: string, content: string) => void;
  saveTab: (path: string) => Promise<void>;
  createEntry: (path: string, isDir: boolean) => Promise<void>;
  renameEntry: (path: string, newPath: string) => Promise<void>;
  deleteEntry: (path: string, recursive: boolean) => Promise<void>;

  loadArtifacts: () => Promise<void>;
  loadChanges: () => Promise<void>;
  revertChange: (changeId?: number) => Promise<void>;
  setPreviewInput: (value: string) => void;
  navigatePreview: () => void;
  appendOutput: (line: string) => void;
  clearOutput: () => void;

  addAttachment: (file: AttachedFile) => void;
  removeAttachment: (path: string) => void;

  handleEvent: (event: any) => void;
}

function buildChatFromMessages(messages: Message[]): ChatItem[] {
  const items: ChatItem[] = [];
  const toolIndex = new Map<string, number>();
  for (const msg of messages) {
    if (msg.role === 'user') {
      items.push({ kind: 'user', id: `u${msg.id}`, text: msg.content });
    } else if (msg.role === 'assistant') {
      if (msg.tool_calls && msg.tool_calls.length > 0) {
        msg.tool_calls.forEach((call, idx) => {
          const key = `${msg.id}:${idx}`;
          toolIndex.set(key, items.length);
          items.push({
            kind: 'tool',
            id: key,
            tool: call.name,
            args: call.arguments || {},
            status: 'ok',
          });
        });
        if (msg.content && msg.content.trim() && !msg.content.trim().startsWith('```')) {
          items.push({ kind: 'assistant', id: `a${msg.id}`, text: msg.content, thinking: msg.thinking || '' });
        }
      } else {
        items.push({ kind: 'assistant', id: `a${msg.id}`, text: msg.content, thinking: msg.thinking || '' });
      }
    } else if (msg.role === 'tool') {
      // Attach the result to the most recent tool item with the same name.
      let result: Record<string, unknown> | undefined;
      try {
        result = JSON.parse(msg.content);
      } catch {
        result = { output: msg.content };
      }
      for (let i = items.length - 1; i >= 0; i -= 1) {
        const item = items[i];
        if (item.kind === 'tool' && item.tool === msg.tool_name && item.result === undefined) {
          items[i] = { ...item, result, status: result && result.ok === false ? 'error' : 'ok' };
          break;
        }
      }
    }
  }
  return items;
}

function findLastAssistant(chat: ChatItem[]): number {
  for (let i = chat.length - 1; i >= 0; i -= 1) {
    if (chat[i].kind === 'assistant') return i;
  }
  return -1;
}

export const useStore = create<State>((set, get) => ({
  connected: false,
  health: null,
  models: [],
  modelsError: '',
  modelNotice: '',
  resolvedDefault: '',
  tools: [],
  settings: null,

  theme: initialTheme(),
  view: 'agent',
  bottomTab: 'terminal',
  bottomVisible: true,
  rightTab: 'chat',
  commandPaletteOpen: false,
  settingsOpen: false,
  sidebarOpen: true,

  workspace: localStorage.getItem('orbit.workspace') || '',
  sessions: [],
  activeSessionId: null,
  manager: null,

  chat: [],
  runStatus: 'idle',
  running: false,
  pendingApproval: null,
  pendingQuestion: null,
  step: 0,
  maxSteps: 25,
  usage: {},

  tree: {},
  expanded: [],
  tabs: [],
  activeTab: null,
  attachments: [],
  fileRefreshKey: 0,

  tasks: [],
  artifacts: [],
  changes: null,
  previewUrl: '',
  previewInput: 'http://localhost:3000',
  agentOutput: [],

  toasts: [],

  // ---------------------------------------------------------------- lifecycle
  async init() {
    if (booted) return;
    booted = true;
    const socket = getAgentSocket();
    socket.onEvent((event) => get().handleEvent(event));
    socket.onStatus((connected) => set({ connected }));
    socket.connect();
    await Promise.all([get().loadHealth(), get().refreshModels(), get().loadSessions(), get().loadSettings(), get().loadTools()]);
    const sessions = get().sessions;
    if (!get().activeSessionId && sessions.length > 0) {
      await get().selectSession(sessions[0].id);
    } else if (sessions.length === 0 && get().workspace) {
      // nothing yet; the workspace picker / empty state handles it
    }
  },

  async loadHealth() {
    try {
      const health = await api.health();
      set({ health });
    } catch (err) {
      set({ health: null });
      get().toast(`Backend unreachable: ${(err as Error).message}`, 'error');
    }
  },

  async refreshModels() {
    try {
      const res = await api.models();
      set({
        models: res.models || [],
        modelsError: res.error || '',
        modelNotice: res.notice || '',
        resolvedDefault: res.resolved_default || '',
      });
    } catch (err) {
      set({ models: [], modelsError: (err as Error).message });
    }
  },

  async loadSettings() {
    try {
      const settings = await api.settings();
      set({ settings, maxSteps: settings.max_steps });
    } catch {
      /* ignore */
    }
  },

  async saveSettings(payload) {
    try {
      const saved = await api.saveSettings(payload);
      set({ settings: saved, maxSteps: saved.max_steps });
      get().toast('Settings saved', 'ok');
    } catch (err) {
      get().toast(`Could not save settings: ${(err as Error).message}`, 'error');
    }
  },

  async loadTools() {
    try {
      set({ tools: await api.tools() });
    } catch {
      /* ignore */
    }
  },

  // -------------------------------------------------------------------- ui
  setTheme(theme) {
    set({ theme });
    applyTheme(theme);
    rememberTheme(theme);
  },
  setView(view) {
    set({ view });
    if (view === 'manager') void get().loadManager();
  },
  setBottomTab(bottomTab) {
    set({ bottomTab, bottomVisible: true });
  },
  setBottomVisible(bottomVisible) {
    set({ bottomVisible });
  },
  setRightTab(rightTab) {
    set({ rightTab });
  },
  setCommandPalette(commandPaletteOpen) {
    set({ commandPaletteOpen });
  },
  setSettingsOpen(settingsOpen) {
    set({ settingsOpen });
  },
  setSidebarOpen(sidebarOpen) {
    set({ sidebarOpen });
  },
  toast(text, tone = 'info') {
    const id = uid();
    set({ toasts: [...get().toasts, { id, text, tone }] });
    window.setTimeout(() => get().dismissToast(id), tone === 'error' ? 9000 : 4000);
  },
  dismissToast(id) {
    set({ toasts: get().toasts.filter((t) => t.id !== id) });
  },

  // -------------------------------------------------------------- workspace
  setWorkspace(path) {
    localStorage.setItem('orbit.workspace', path);
    set({ workspace: path, tree: {}, expanded: [] });
  },

  async loadSessions() {
    try {
      const sessions = await api.sessions();
      set({ sessions });
    } catch (err) {
      get().toast(`Could not load sessions: ${(err as Error).message}`, 'error');
    }
  },

  async createSession(opts) {
    const workspace = opts?.workspace || get().workspace;
    if (!workspace) {
      get().toast('Pick a workspace folder first', 'error');
      return null;
    }
    try {
      const session: Session = await api.createSession({
        workspace,
        model: opts?.model,
        title: opts?.title,
        mode: 'normal',
        approval_mode: 'auto_edits',
      });
      if (session.notice) get().toast(session.notice, 'info');
      set({ workspace: session.workspace });
      localStorage.setItem('orbit.workspace', session.workspace);
      await get().loadSessions();
      await get().selectSession(session.id);
      return session;
    } catch (err) {
      get().toast(`Could not create session: ${(err as Error).message}`, 'error');
      return null;
    }
  },

  async selectSession(id) {
    set({
      activeSessionId: id,
      chat: [],
      pendingApproval: null,
      pendingQuestion: null,
      tasks: [],
      artifacts: [],
      changes: null,
      tabs: [],
      activeTab: null,
      step: 0,
    });
    const session = get().sessions.find((s) => s.id === id) || (await api.session(id).catch(() => null));
    if (session) {
      set({ workspace: session.workspace, runStatus: session.status });
      localStorage.setItem('orbit.workspace', session.workspace);
    }
    await Promise.all([get().loadMessages(id), get().loadTree('.', true), get().loadArtifacts(), get().loadChanges(), get().loadManager()]);
  },

  async updateSession(id, patch) {
    try {
      const updated = await api.updateSession(id, patch);
      set({ sessions: get().sessions.map((s) => (s.id === id ? { ...s, ...updated } : s)) });
    } catch (err) {
      get().toast(`Update failed: ${(err as Error).message}`, 'error');
    }
  },

  async deleteSession(id) {
    try {
      await api.deleteSession(id);
      const remaining = get().sessions.filter((s) => s.id !== id);
      set({ sessions: remaining });
      if (get().activeSessionId === id) {
        set({ activeSessionId: null });
        if (remaining.length > 0) await get().selectSession(remaining[0].id);
      }
      get().toast('Session deleted', 'ok');
    } catch (err) {
      get().toast(`Delete failed: ${(err as Error).message}`, 'error');
    }
  },

  async exportSession() {
    const id = get().activeSessionId;
    const session = get().sessions.find((s) => s.id === id);
    if (!id || !session) {
      get().toast('Open a session first', 'info');
      return;
    }
    try {
      const md = await api.exportSession(id);
      const blob = new Blob([md], { type: 'text/markdown' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `orbit-${session.title.replace(/[^\w.-]+/g, '_')}-${id}.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      get().toast(`Export failed: ${(err as Error).message}`, 'error');
    }
  },

  async loadManager() {    try {
      set({ manager: await api.manager() });
    } catch {
      /* ignore */
    }
  },

  // ------------------------------------------------------------------ chat
  async loadMessages(sessionId) {
    try {
      const messages: Message[] = await api.messages(sessionId);
      if (get().activeSessionId !== sessionId) return;
      set({ chat: buildChatFromMessages(messages) });
    } catch {
      /* ignore */
    }
  },

  sendGoal(goal) {
    const sessionId = get().activeSessionId;
    if (!sessionId) {
      get().toast('Create or select a session first', 'error');
      return;
    }
    const attachments = get().attachments;
    let text = goal.trim();
    if (attachments.length > 0) {
      const blocks = attachments
        .map((a) => `<file path="${a.path}">\n${a.content}\n</file>`)
        .join('\n\n');
      text += `\n\nContext files:\n${blocks}`;
    }
    if (!text) return;
    const chat = get().chat;
    // Close any dangling streaming assistant item.
    const updated = chat.map((item) => (item.kind === 'assistant' ? { ...item, streaming: false } : item));
    updated.push({ kind: 'user', id: uid(), text: goal.trim(), attachments });
    set({
      chat: updated,
      running: true,
      runStatus: 'running',
      step: 0,
      attachments: [],
      pendingApproval: null,
      pendingQuestion: null,
    });
    getAgentSocket().send({ type: 'run', session_id: sessionId, goal: text });
  },

  stopRun() {
    const sessionId = get().activeSessionId;
    if (!sessionId) return;
    getAgentSocket().send({ type: 'stop', session_id: sessionId });
    set({ running: false, pendingApproval: null, pendingQuestion: null, runStatus: 'stopped' });
    get().toast('Stopping the run...', 'info');
  },

  async setApprovalMode(mode) {
    const id = get().activeSessionId;
    if (!id) return;
    await get().updateSession(id, { approval_mode: mode });
  },

  async setMode(mode) {
    const id = get().activeSessionId;
    if (!id) return;
    await get().updateSession(id, { mode });
  },

  async setModel(model) {
    const id = get().activeSessionId;
    if (!id) return;
    await get().updateSession(id, { model });
    get().toast(`Model set to ${model}`, 'ok');
  },

  respondApproval(decision, comment) {
    const pending = get().pendingApproval;
    if (!pending) return;
    getAgentSocket().send({
      type: pending.action === 'plan' ? 'plan_decision' : 'approval',
      request_id: pending.request_id,
      decision,
      comment,
    });
    set({
      pendingApproval: null,
      chat: get().chat.map((item) =>
        item.kind === 'approval' && item.requestId === pending.request_id
          ? { ...item, decision, comment }
          : item,
      ),
    });
    if (decision === 'reject' && pending.action === 'plan') {
      get().toast('Plan rejected - the agent will revise it', 'info');
    }
  },

  respondQuestion(answer) {
    const pending = get().pendingQuestion;
    if (!pending) return;
    getAgentSocket().send({ type: 'answer', request_id: pending.request_id, answer });
    set({
      pendingQuestion: null,
      chat: get().chat.map((item) =>
        item.kind === 'question' && item.requestId === pending.request_id ? { ...item, answer } : item,
      ),
    });
  },

  // ----------------------------------------------------------------- files
  async loadTree(path, force) {
    const state = get();
    if (!force && state.tree[path] && state.tree[path].length > 0) return;
    const session = state.sessions.find((s) => s.id === state.activeSessionId);
    const workspace = session?.workspace || state.workspace;
    if (!workspace && !state.activeSessionId) return;
    try {
      const res = await api.tree({ session_id: state.activeSessionId || undefined, workspace: state.activeSessionId ? undefined : workspace, path });
      set({ tree: { ...get().tree, [path]: res.entries } });
    } catch (err) {
      get().toast(`Could not list ${path}: ${(err as Error).message}`, 'error');
    }
  },

  toggleExpand(path) {
    const expanded = get().expanded;
    if (expanded.includes(path)) {
      set({ expanded: expanded.filter((p) => p !== path) });
    } else {
      set({ expanded: [...expanded, path] });
      void get().loadTree(path);
    }
  },

  async openFile(path) {
    const state = get();
    const existing = state.tabs.find((t) => t.path === path);
    if (existing) {
      set({ activeTab: path });
      return;
    }
    try {
      const res = await api.readFile({ session_id: state.activeSessionId || undefined, workspace: state.activeSessionId ? undefined : state.workspace, path });
      const tab: OpenTab = {
        path: res.path,
        content: res.content,
        original: res.content,
        language: res.language,
        dirty: false,
        binary: res.binary,
      };
      set({ tabs: [...get().tabs, tab], activeTab: res.path });
    } catch (err) {
      get().toast(`Could not open ${path}: ${(err as Error).message}`, 'error');
    }
  },

  closeTab(path) {
    const tabs = get().tabs.filter((t) => t.path !== path);
    const activeTab = get().activeTab === path ? tabs[tabs.length - 1]?.path ?? null : get().activeTab;
    set({ tabs, activeTab });
  },

  setTabContent(path, content) {
    set({
      tabs: get().tabs.map((t) => (t.path === path ? { ...t, content, dirty: content !== t.original } : t)),
    });
  },

  async saveTab(path) {
    const state = get();
    const tab = state.tabs.find((t) => t.path === path);
    if (!tab || !tab.dirty) return;
    try {
      await api.writeFile({ session_id: state.activeSessionId || undefined, workspace: state.activeSessionId ? undefined : state.workspace }, path, tab.content);
      set({ tabs: get().tabs.map((t) => (t.path === path ? { ...t, original: t.content, dirty: false } : t)) });
      get().toast(`Saved ${path}`, 'ok');
      void get().loadChanges();
    } catch (err) {
      get().toast(`Save failed: ${(err as Error).message}`, 'error');
    }
  },

  async createEntry(path, isDir) {
    const state = get();
    try {
      await api.createEntry({ session_id: state.activeSessionId || undefined, workspace: state.activeSessionId ? undefined : state.workspace }, path, isDir);
      const parent = path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '.';
      await get().loadTree(parent, true);
      get().toast(`Created ${path}`, 'ok');
    } catch (err) {
      get().toast(`Create failed: ${(err as Error).message}`, 'error');
    }
  },

  async renameEntry(path, newPath) {
    const state = get();
    try {
      await api.renameEntry({ session_id: state.activeSessionId || undefined, workspace: state.activeSessionId ? undefined : state.workspace }, path, newPath);
      set({ tree: {}, tabs: get().tabs.map((t) => (t.path === path ? { ...t, path: newPath } : t)) });
      await get().loadTree('.', true);
      get().toast(`Renamed to ${newPath}`, 'ok');
    } catch (err) {
      get().toast(`Rename failed: ${(err as Error).message}`, 'error');
    }
  },

  async deleteEntry(path, recursive) {
    const state = get();
    try {
      await api.deleteEntry({ session_id: state.activeSessionId || undefined, workspace: state.activeSessionId ? undefined : state.workspace }, path, recursive);
      set({ tree: {} });
      if (get().tabs.some((t) => t.path === path)) get().closeTab(path);
      await get().loadTree('.', true);
      get().toast(`Deleted ${path}`, 'ok');
    } catch (err) {
      get().toast(`Delete failed: ${(err as Error).message}`, 'error');
    }
  },

  // -------------------------------------------------- artifacts & changes
  async loadArtifacts() {
    const id = get().activeSessionId;
    if (!id) return;
    try {
      const res = await api.artifacts(id);
      if (get().activeSessionId !== id) return;
      set({ artifacts: res.artifacts, tasks: res.tasks || [] });
    } catch {
      /* ignore */
    }
  },

  async loadChanges() {
    const id = get().activeSessionId;
    if (!id) return;
    try {
      const res: ChangesResponse = await api.changes(id);
      if (get().activeSessionId !== id) return;
      set({ changes: res });
    } catch {
      /* ignore */
    }
  },

  async revertChange(changeId) {
    const id = get().activeSessionId;
    if (!id) return;
    try {
      const res = await api.revert(id, changeId);
      get().toast(`Reverted ${res.count ?? 1} change(s)`, 'ok');
      await Promise.all([get().loadChanges(), get().loadTree('.', true)]);
      // Reload open tabs whose file changed on disk.
      const tabs = get().tabs;
      for (const tab of tabs) {
        if (!tab.dirty) await get().openFile(tab.path).catch(() => undefined);
      }
      set({ tabs: get().tabs.map((t) => ({ ...t })), fileRefreshKey: get().fileRefreshKey + 1 });
    } catch (err) {
      get().toast(`Revert failed: ${(err as Error).message}`, 'error');
    }
  },

  setPreviewInput(previewInput) {
    set({ previewInput });
  },

  navigatePreview() {
    const input = get().previewInput.trim();
    if (!input) return;
    const url = /^https?:\/\//.test(input) ? input : `http://${input}`;
    set({ previewUrl: url });
  },

  appendOutput(line) {
    const lines = get().agentOutput;
    const next = lines.length > 2000 ? lines.slice(-1500) : lines.slice();
    next.push(line);
    set({ agentOutput: next });
  },

  clearOutput() {
    set({ agentOutput: [] });
  },

  addAttachment(file) {
    if (get().attachments.some((a) => a.path === file.path)) return;
    set({ attachments: [...get().attachments, file] });
  },

  removeAttachment(path) {
    set({ attachments: get().attachments.filter((a) => a.path !== path) });
  },

  // ---------------------------------------------------------------- events
  handleEvent(event) {
    const state = get();
    const type = event.type as string;
    const sid = event.session_id as string | undefined;
    const data = (event.data || {}) as Record<string, any>;
    const isActive = !sid || sid === state.activeSessionId;

    switch (type) {
      case 'token': {
        if (!isActive) return;
        const chat = state.chat.slice();
        let idx = findLastAssistant(chat);
        if (idx === -1 || !(chat[idx] as any).streaming) {
          chat.push({ kind: 'assistant', id: uid(), text: data.text || '', thinking: '', streaming: true });
        } else {
          const item = chat[idx] as Extract<ChatItem, { kind: 'assistant' }>;
          chat[idx] = { ...item, text: item.text + (data.text || '') };
        }
        set({ chat });
        return;
      }
      case 'thinking': {
        if (!isActive) return;
        const chat = state.chat.slice();
        let idx = findLastAssistant(chat);
        if (idx === -1) {
          chat.push({ kind: 'assistant', id: uid(), text: '', thinking: data.text || '', streaming: true });
        } else {
          const item = chat[idx] as Extract<ChatItem, { kind: 'assistant' }>;
          chat[idx] = { ...item, thinking: item.thinking + (data.text || ''), streaming: true };
        }
        set({ chat });
        return;
      }
      case 'tool_call': {
        if (!isActive) return;
        const chat = state.chat.map((item) => (item.kind === 'assistant' ? { ...item, streaming: false } : item));
        chat.push({
          kind: 'tool',
          id: data.id || uid(),
          tool: data.tool || 'tool',
          args: data.args || {},
          status: 'running',
        });
        set({ chat });
        return;
      }
      case 'tool_result': {
        if (!isActive) return;
        if (data.tool === 'browser_screenshot' && data.image) {
          const chat = state.chat.slice();
          chat.push({ kind: 'screenshot', id: uid(), image: data.image, caption: data.caption || '' });
          set({ chat });
          return;
        }
        const chat = state.chat.slice();
        for (let i = chat.length - 1; i >= 0; i -= 1) {
          const item = chat[i];
          if (item.kind === 'tool' && item.id === data.id) {
            chat[i] = {
              ...item,
              status: data.ok === false || (data.result && data.result.ok === false) ? 'error' : 'ok',
              result: data.result,
              durationMs: data.duration_ms,
            };
            break;
          }
        }
        set({ chat });
        return;
      }
      case 'info': {
        if (!isActive || !data.message) return;
        set({ chat: [...state.chat, { kind: 'info', id: uid(), text: String(data.message), tone: 'info' }] });
        return;
      }
      case 'error': {
        if (!isActive) return;
        set({ chat: [...state.chat, { kind: 'info', id: uid(), text: String(data.message || 'Unknown error'), tone: 'error' }] });
        return;
      }
      case 'step': {
        if (!isActive) return;
        if (data.max_steps) set({ maxSteps: data.max_steps });
        if (typeof data.step === 'number') set({ step: data.step });
        return;
      }
      case 'approval_request': {
        if (!isActive) return;
        const request = { ...(data as unknown as ApprovalRequest), session_id: sid || '' };
        set({
          pendingApproval: request,
          running: true,
          runStatus: 'waiting',
          chat: [...state.chat, { kind: 'approval', id: uid(), requestId: request.request_id, request }],
        });
        return;
      }
      case 'approval_result': {
        if (!isActive) return;
        set({
          chat: state.chat.map((item) =>
            item.kind === 'approval' && !item.decision && item.request.action === data.action
              ? { ...item, decision: data.decision, comment: data.comment }
              : item,
          ),
        });
        return;
      }
      case 'question': {
        if (!isActive) return;
        const request: QuestionRequest = {
          request_id: data.request_id,
          session_id: sid || '',
          question: data.question || '',
          options: data.options || [],
        };
        set({
          pendingQuestion: request,
          runStatus: 'waiting',
          chat: [...state.chat, { kind: 'question', id: uid(), requestId: request.request_id, question: request.question, options: request.options }],
        });
        return;
      }
      case 'plan_proposed': {
        if (!isActive) return;
        set({
          runStatus: 'waiting',
          tasks: data.tasks || state.tasks,
          chat: [
            ...state.chat,
            { kind: 'plan', id: uid(), content: String(data.content || ''), tasks: (data.tasks as Task[]) || [] },
          ],
        });
        return;
      }
      case 'plan_update': {
        if (!isActive) return;
        set({ tasks: (data.tasks as Task[]) || [] });
        return;
      }
      case 'artifact_update': {
        if (!isActive) return;
        void get().loadArtifacts();
        return;
      }
      case 'checkpoint': {
        if (!isActive) return;
        void get().loadChanges();
        return;
      }
      case 'file_changed': {
        if (!isActive) return;
        const path = String(data.path || '');
        const tabs = get().tabs;
        const tab = tabs.find((t) => t.path === path);
        if (tab && !data.deleted) {
          void api
            .readFile({ session_id: state.activeSessionId || undefined, path })
            .then((res) => {
              set({
                tabs: get().tabs.map((t) =>
                  t.path === path ? { ...t, content: res.content, original: res.content, dirty: false, language: res.language } : t,
                ),
              });
            })
            .catch(() => undefined);
        }
        if (data.deleted && tab) get().closeTab(path);
        void get().loadTree('.', true);
        return;
      }
      case 'command_output': {
        if (!isActive) return;
        if (data.phase === 'start') {
          get().appendOutput(`$ ${data.command}`);
        } else if (data.phase === 'chunk') {
          get().appendOutput(String(data.text || '').replace(/\r?\n$/, ''));
        } else if (data.phase === 'end') {
          get().appendOutput(`[exit ${data.exit_code}${data.timed_out ? ' (timed out)' : ''}${data.cancelled ? ' (cancelled)' : ''}] in ${data.duration_seconds}s`);
          get().appendOutput('');
        }
        return;
      }
      case 'usage': {
        if (!isActive) return;
        set({
          usage: {
            tokensPerSecond: data.tokens_per_second,
            elapsedMs: data.elapsed_ms,
            contextTokens: state.usage.contextTokens,
            numCtx: state.usage.numCtx,
          },
        });
        return;
      }
      case 'context_info': {
        if (!isActive) return;
        set({
          usage: {
            ...state.usage,
            contextTokens: data.approximate_tokens,
            numCtx: data.num_ctx,
          },
        });
        return;
      }
      case 'session_update': {
        const status = data.status as string;
        const patch: Partial<Session> = {};
        if (status) patch.status = status as Session['status'];
        if (data.current_task) patch.current_task = data.current_task;
        if (data.last_action) patch.last_action = data.last_action;
        if (Object.keys(patch).length > 0 && sid) {
          set({ sessions: get().sessions.map((s) => (s.id === sid ? { ...s, ...patch } : s)) });
        }
        if (isActive && status) set({ runStatus: status, running: status === 'running' || status === 'waiting' });
        if (state.view === 'manager') void get().loadManager();
        return;
      }
      case 'done': {
        if (!isActive) {
          if (state.view === 'manager') void get().loadManager();
          return;
        }
        const chat = get().chat.map((item) => (item.kind === 'assistant' ? { ...item, streaming: false } : item));
        set({ chat, running: false, runStatus: String(data.status || 'done'), pendingApproval: null, pendingQuestion: null });
        void get().loadChanges();
        void get().loadArtifacts();
        void get().loadTree('.', true);
        void get().loadSessions();
        if (data.summary) get().toast(String(data.summary), data.status === 'failed' ? 'error' : 'ok');
        return;
      }
      default:
        return;
    }
  },
}));
