/** Shared types mirroring the backend models (backend/models.py). */

export type ApprovalMode = 'ask' | 'auto_edits' | 'full_auto';
export type AgentMode = 'normal' | 'plan' | 'fast';
export type SessionStatus = 'idle' | 'running' | 'waiting' | 'done' | 'failed' | 'stopped' | 'planning';

export interface ModelInfo {
  name: string;
  size?: number | null;
  parameter_size?: string | null;
  quantization?: string | null;
  family?: string | null;
  modified_at?: string | null;
}

export interface ModelsResponse {
  online: boolean;
  models: ModelInfo[];
  default_model: string;
  resolved_default: string;
  notice: string;
  error: string;
}

export interface Session {
  id: string;
  title: string;
  workspace: string;
  model: string;
  mode: AgentMode;
  approval_mode: ApprovalMode;
  status: SessionStatus;
  created_at: string;
  updated_at: string;
  meta: Record<string, unknown>;
  current_task?: string;
  last_action?: string;
  notice?: string;
}

export interface Message {
  id: number;
  session_id: string;
  seq: number;
  role: 'user' | 'assistant' | 'tool' | 'system';
  content: string;
  thinking: string;
  tool_calls: Array<{ name: string; arguments: Record<string, unknown> }>;
  tool_name: string;
  created_at: string;
}

export interface ChangeEntry {
  id: number;
  session_id: string;
  step: number;
  path: string;
  kind: string;
  added: number;
  removed: number;
  reverted: number;
  created_at: string;
}

export interface FileChangeGroup {
  path: string;
  added: number;
  removed: number;
  changes: number;
  reverted: boolean;
}

export interface ChangesResponse {
  changes: ChangeEntry[];
  files: FileChangeGroup[];
  total_added: number;
  total_removed: number;
}

export interface DiffResponse {
  id: number;
  path: string;
  kind: string;
  before: string;
  after: string;
  diff: string;
  added: number;
  removed: number;
  reverted: boolean;
}

export interface Artifact {
  name: string;
  size: number;
  updated_at: number;
  content: string;
}

export interface Task {
  id: number | string;
  title: string;
  status: 'todo' | 'in_progress' | 'done' | 'blocked';
}

export interface ArtifactsResponse {
  artifacts: Artifact[];
  tasks: Task[];
}

export interface ToolInfo {
  name: string;
  description: string;
  enabled: boolean;
  mutating: boolean;
  schema: Record<string, unknown>;
}

export interface Settings {
  temperature: number;
  num_ctx: number;
  max_steps: number;
  system_prompt_extra: string;
  disabled_tools: string[];
}

export interface TreeNode {
  name: string;
  path: string;
  type: 'file' | 'dir';
  size: number;
  children?: TreeNode[] | null;
}

export interface ManagerCard {
  session_id: string;
  title: string;
  workspace: string;
  model?: string;
  mode?: string;
  approval_mode?: string;
  status: SessionStatus;
  current_task: string;
  last_action: string;
  step: number;
  running: boolean;
  started_at: number;
  goal?: string;
}

export interface ManagerResponse {
  cards: ManagerCard[];
  idle: ManagerCard[];
  stats: { active: number; running: number };
}

export interface Health {
  status: string;
  ollama_online: boolean;
  ollama_host: string;
  default_model: string;
  database: string;
  terminal_backend: string;
  browser_available: boolean;
  web_search_available: boolean;
  tools: string[];
  active_runs: { active: number; running: number };
}

export interface AgentEvent {
  type: string;
  session_id?: string;
  data: Record<string, any>;
  ts?: string;
}

export interface ApprovalRequest {
  request_id: string;
  session_id: string;
  action: string;
  path?: string;
  command?: string;
  cwd?: string;
  diff?: string;
  added?: number;
  removed?: number;
  reason?: string;
  notes?: string[];
  risk?: string;
  timeout?: number;
  plan?: string;
  tasks?: Task[];
}

export interface QuestionRequest {
  request_id: string;
  session_id: string;
  question: string;
  options: string[];
}

export interface UsageInfo {
  elapsed_ms?: number;
  tokens_per_second?: number | null;
  eval_count?: number;
  prompt_eval_count?: number;
}

/** Chat rendering model. */
export type ChatItem =
  | { kind: 'user'; id: string; text: string; attachments?: AttachedFile[] }
  | { kind: 'assistant'; id: string; text: string; thinking: string; usage?: UsageInfo; streaming?: boolean }
  | {
      kind: 'tool';
      id: string;
      tool: string;
      args: Record<string, unknown>;
      status: 'running' | 'ok' | 'error';
      result?: Record<string, unknown>;
      durationMs?: number;
    }
  | { kind: 'info'; id: string; text: string; tone: 'info' | 'error' | 'warn' }
  | { kind: 'screenshot'; id: string; image: string; caption: string }
  | { kind: 'plan'; id: string; content: string; tasks: Task[] }
  | { kind: 'question'; id: string; requestId: string; question: string; options: string[]; answer?: string }
  | { kind: 'approval'; id: string; requestId: string; request: ApprovalRequest; decision?: string; comment?: string };

export interface AttachedFile {
  path: string;
  content: string;
  truncated?: boolean;
}

export interface OpenTab {
  path: string;
  content: string;
  original: string;
  language: string;
  dirty: boolean;
  binary?: boolean;
}

export type ViewName = 'agent' | 'manager';
export type BottomTab = 'terminal' | 'output' | 'changes' | 'preview';
export type RightTab = 'chat' | 'artifacts';
