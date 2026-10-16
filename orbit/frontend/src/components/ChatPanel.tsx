/**
 * The agent panel: assistant output, the step timeline, approvals, questions,
 * plans and the goal composer. This is the hero of the app.
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { ChevronRight, Paperclip } from 'lucide-react';
import { useStore } from '../store/useStore';
import Markdown from './Markdown';
import PlanPanel from './PlanPanel';
import type { ApprovalRequest, ChatItem, Task } from '../types';

type AssistantItem = Extract<ChatItem, { kind: 'assistant' }>;
type ToolItem = Extract<ChatItem, { kind: 'tool' }>;
type DotTone = 'accent' | 'running' | 'ok' | 'error' | 'warn' | 'info' | 'muted';

const TOOL_LABEL: Record<string, string> = {
  write_file: 'Write file',
  edit_file: 'Edit file',
  delete_file: 'Delete file',
  read_file: 'Read file',
  list_dir: 'List directory',
  find_files: 'Find files',
  search_files: 'Search files',
  run_command: 'Run command',
  fetch_url: 'Fetch URL',
  web_search: 'Web search',
  browser_task: 'Browser task',
  update_plan: 'Update plan',
  mark_task: 'Mark task',
  ask_user: 'Ask user',
  save_memory: 'Save memory',
  write_artifact: 'Write artifact',
  read_artifact: 'Read artifact',
};

/** Tool calls and results that sit on the timeline rail. */
function isAgentStep(item: ChatItem | undefined): boolean {
  return item != null && item.kind !== 'user';
}

/** Which colour the step's dot takes. */
function dotTone(item: ChatItem, pendingApprovalId: string | undefined, pendingQuestionId: string | undefined): DotTone {
  switch (item.kind) {
    case 'assistant':
      return 'accent';
    case 'tool':
      return item.status === 'running' ? 'running' : item.status === 'error' ? 'error' : 'ok';
    case 'info':
      return item.tone === 'error' ? 'error' : item.tone === 'warn' ? 'warn' : 'muted';
    case 'plan':
      return 'info';
    case 'question':
      return pendingQuestionId === item.requestId ? 'warn' : 'muted';
    case 'approval': {
      if (pendingApprovalId === item.requestId) return 'warn';
      if (!item.decision) return 'muted';
      return item.decision === 'reject' ? 'error' : 'ok';
    }
    default:
      return 'muted';
  }
}

// ---------------------------------------------------------------------------
// Timeline
// ---------------------------------------------------------------------------

function StepDot({ tone }: { tone: DotTone }) {
  if (tone === 'running') {
    return (
      <span
        className="block h-[9px] w-[9px] animate-spin-slow rounded-full p-[2px]"
        style={{ backgroundImage: 'var(--agent-grad)' }}
      >
        <span className="block h-full w-full rounded-full bg-panel" />
      </span>
    );
  }
  const color = {
    accent: 'bg-accent',
    ok: 'bg-add',
    error: 'bg-del',
    warn: 'bg-warn',
    info: 'bg-info',
    muted: 'bg-faint',
  }[tone];
  return <span className={`block h-[9px] w-[9px] rounded-full ${color}`} />;
}

function TimelineRow({ cont, tone, children }: { cont: boolean; tone: DotTone; children: ReactNode }) {
  return (
    <div className="relative pl-6">
      <span className={`absolute left-[7px] w-px bg-line ${cont ? 'bottom-0 top-0' : 'top-0 h-3'}`} aria-hidden />
      <span className="absolute left-[3px] top-[7px] z-10">
        <StepDot tone={tone} />
      </span>
      {children}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Blocks
// ---------------------------------------------------------------------------

function DiffBlock({ diff }: { diff: string }) {
  const lines = useMemo(() => diff.split('\n'), [diff]);
  if (!diff.trim()) return null;
  return (
    <pre className="mt-2 max-h-72 overflow-auto rounded-md bg-app p-2.5 font-mono text-xs leading-[1.55]">
      {lines.map((line, idx) => {
        const cls = line.startsWith('+++') || line.startsWith('---')
          ? 'text-faint'
          : line.startsWith('+')
            ? 'text-add'
            : line.startsWith('-')
              ? 'text-del'
              : line.startsWith('@@')
                ? 'text-info'
                : 'text-muted';
        return (
          <div key={idx} className={cls}>
            {line || ' '}
          </div>
        );
      })}
    </pre>
  );
}

function CodeBlock({ children }: { children: ReactNode }) {
  return (
    <pre className="mt-1.5 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-md bg-app p-2.5 font-mono text-xs leading-[1.55] text-muted">
      {children}
    </pre>
  );
}

function resultPreview(result: Record<string, any>): string {
  const preferred = ['output', 'stdout', 'text', 'content', 'result', 'message', 'error'];
  for (const key of preferred) {
    const value = result[key];
    if (typeof value === 'string' && value.trim()) return value;
  }
  try {
    return JSON.stringify(result, null, 2);
  } catch {
    return String(result);
  }
}

function ToolRow({ item }: { item: ToolItem }) {
  const [open, setOpen] = useState(false);
  const result = item.result as Record<string, any> | undefined;
  const filePath = (item.args.path as string) || (result?.path as string) || '';
  const command = (item.args.command as string) || '';
  const summary =
    command || filePath || (item.args.pattern as string) || (item.args.url as string) || (item.args.query as string) || '';

  return (
    <div className="py-1">
      <button className="flex w-full items-baseline gap-2 text-left outline-none" onClick={() => setOpen((v) => !v)}>
        <span className="shrink-0 text-xs font-medium text-fg">{TOOL_LABEL[item.tool] || item.tool}</span>
        {result?.ok === false && <span className="pill bg-del/15 text-del">failed</span>}
        {result?.blocked ? <span className="pill bg-del/15 text-del">blocked</span> : null}
        {result?.rejected ? <span className="pill bg-warn/15 text-warn">rejected</span> : null}
        {summary && <span className="min-w-0 flex-1 truncate font-mono text-2xs text-muted">{summary}</span>}
        <span className="ml-auto shrink-0 text-2xs tabular-nums text-muted">
          {item.durationMs != null ? `${item.durationMs} ms` : ''}
        </span>
        <ChevronRight
          size={12}
          strokeWidth={1.5}
          className={`shrink-0 text-faint transition-transform duration-150 ${open ? 'rotate-90' : ''}`}
        />
      </button>

      <div className="grid transition-[grid-template-rows] duration-150 ease-out" style={{ gridTemplateRows: open ? '1fr' : '0fr' }}>
        <div className="overflow-hidden">
          <div className="pt-1.5">
            <div className="text-2xs font-medium text-muted">Arguments</div>
            <CodeBlock>{JSON.stringify(item.args, null, 2)}</CodeBlock>
            {result && (
              <>
                <div className="mt-2 text-2xs font-medium text-muted">Result</div>
                {typeof result.diff === 'string' && result.diff.trim() ? <DiffBlock diff={result.diff} /> : null}
                <CodeBlock>{resultPreview(result)}</CodeBlock>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function ApprovalCard({ request, decision, comment, pending }: { request: ApprovalRequest; decision?: string; comment?: string; pending: boolean }) {
  const respondApproval = useStore((s) => s.respondApproval);
  const [note, setNote] = useState('');
  const isCommand = request.action === 'run_command';
  const isPlan = request.action === 'plan';
  const verb = isPlan ? 'Plan' : isCommand ? 'Command' : 'Changes';
  const approveLabel = isPlan ? 'Approve plan' : isCommand ? 'Approve command' : 'Approve changes';

  if (!pending && decision) {
    const approved = decision === 'approve' || decision === 'approve_always';
    return (
      <div className="py-1 text-xs text-muted">
        <span className={approved ? 'text-add' : 'text-del'}>
          {approved ? 'Approved' : 'Rejected'}
          {decision === 'approve_always' ? ' for this session' : ''}
        </span>
        <span className="ml-2 text-fg">{verb}</span>
        {request.path && <span className="ml-2 font-mono text-2xs text-muted">{request.path}</span>}
        {isCommand && request.command && <span className="ml-2 font-mono text-2xs text-muted">{request.command}</span>}
        {comment && <span className="ml-2 text-muted">Note: {comment}</span>}
      </div>
    );
  }

  return (
    <div className="my-1.5 rounded-panel border-l-[3px] border-l-warn bg-raised p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-semibold text-fg">Approval needed</span>
        <span className="pill bg-warn/15 text-warn">{verb}</span>
        {request.risk && request.risk !== 'safe' && <span className="chip">{request.risk}</span>}
      </div>
      {request.reason && <p className="mt-1 max-w-[72ch] text-2xs text-muted">{request.reason}</p>}

      <div className="mt-2">
        {isPlan && <PlanPanel content={request.plan || ''} tasks={(request.tasks as Task[]) || []} title="Proposed plan" compact />}

        {isCommand && (
          <div>
            <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-md bg-app p-2.5 font-mono text-xs leading-[1.55] text-fg">
              {request.command}
            </pre>
            <div className="mt-1.5 flex flex-wrap gap-3 text-2xs text-muted">
              {request.cwd && (
                <span>
                  Folder <span className="font-mono">{request.cwd}</span>
                </span>
              )}
              {request.timeout ? <span>Stops after {request.timeout}s</span> : null}
            </div>
          </div>
        )}

        {!isCommand && !isPlan && request.path && (
          <div className="text-xs text-fg">
            <span className="font-mono">{request.path}</span>
            {request.added != null && <span className="ml-2 text-add">+{request.added}</span>}
            {request.removed != null && <span className="ml-1 text-del">-{request.removed}</span>}
          </div>
        )}

        {!isPlan && request.diff ? <DiffBlock diff={request.diff} /> : null}

        {request.notes && request.notes.length > 0 && (
          <ul className="mt-2 list-disc space-y-0.5 pl-5 text-2xs text-muted">
            {request.notes.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        )}
      </div>

      <input className="input mt-2.5" placeholder="Optional note for the agent" value={note} onChange={(e) => setNote(e.target.value)} />

      <div className="mt-2.5 flex flex-wrap items-center gap-2">
        <button className="btn btn-primary" onClick={() => respondApproval('approve', note.trim() || undefined)}>
          {approveLabel}
        </button>
        <button className="btn btn-danger" onClick={() => respondApproval('reject', note.trim() || undefined)}>
          Reject
        </button>
        {!isPlan && (
          <button
            className="btn btn-ghost ml-auto"
            onClick={() => respondApproval('approve_always', note.trim() || undefined)}
            title="Approve now and stop asking for this action"
          >
            Always allow this session
          </button>
        )}
      </div>
    </div>
  );
}

function QuestionCard({ question, options, answer, pending }: { question: string; options: string[]; answer?: string; pending: boolean }) {
  const respondQuestion = useStore((s) => s.respondQuestion);
  const [text, setText] = useState('');

  if (!pending) {
    return (
      <div className="py-1 text-xs">
        <div className="text-muted">{question}</div>
        {answer && <div className="mt-0.5 text-fg">You said: {answer}</div>}
      </div>
    );
  }

  return (
    <div className="my-1.5 rounded-panel border-l-[3px] border-l-info bg-raised p-3">
      <div className="text-xs font-semibold text-fg">The agent has a question</div>
      <p className="mt-1 max-w-[72ch] text-sm leading-[1.6] text-fg">{question}</p>
      {options.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {options.map((option) => (
            <button key={option} className="btn btn-secondary" onClick={() => respondQuestion(option)}>
              {option}
            </button>
          ))}
        </div>
      )}
      <div className="mt-2 flex gap-2">
        <input
          className="input flex-1"
          placeholder="Your answer"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && text.trim()) respondQuestion(text.trim());
          }}
        />
        <button className="btn btn-primary" disabled={!text.trim()} onClick={() => respondQuestion(text.trim())}>
          Send
        </button>
      </div>
    </div>
  );
}

function AssistantRow({ item, onAttach }: { item: AssistantItem; onAttach?: (id: string) => void }) {
  const [showThinking, setShowThinking] = useState(false);
  return (
    <div className="py-0.5">
      {item.thinking && (
        <div className="mb-1">
          <button
            className="flex items-center gap-1 text-2xs text-muted outline-none transition-colors hover:text-fg"
            onClick={() => setShowThinking((v) => !v)}
          >
            <ChevronRight size={12} strokeWidth={1.5} className={`transition-transform duration-150 ${showThinking ? 'rotate-90' : ''}`} />
            Thinking
          </button>
          {showThinking && (
            <pre className="mt-1 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded-md bg-app p-2.5 font-mono text-xs leading-[1.55] text-muted">
              {item.thinking}
            </pre>
          )}
        </div>
      )}
      <div className="max-w-[72ch] text-sm leading-[1.6] text-fg">
        <Markdown text={item.text} />
        {item.streaming && (
          <span className="ml-0.5 inline-block h-[15px] w-[7px] animate-caret align-text-bottom" style={{ backgroundImage: 'var(--agent-grad)' }} />
        )}
      </div>
      {onAttach && item.text.includes('```') && (
        <button className="mt-1 text-2xs text-muted outline-none transition-colors hover:text-accent" onClick={() => onAttach(item.id)}>
          Attach code as context
        </button>
      )}
    </div>
  );
}

function UserBubble({ item }: { item: Extract<ChatItem, { kind: 'user' }> }) {
  return (
    <div className="my-2 flex justify-end">
      <div className="max-w-[85%] rounded-panel rounded-br-[4px] bg-raised px-3 py-2 text-sm leading-[1.6] text-fg">
        <div className="whitespace-pre-wrap break-words">{item.text}</div>
        {item.attachments && item.attachments.length > 0 && (
          <div className="mt-1.5 flex flex-wrap gap-1">
            {item.attachments.map((a) => (
              <span key={a.path} className="pill bg-app/60 font-mono text-muted">
                {a.path}
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Composer
// ---------------------------------------------------------------------------
function Composer() {
  const [goal, setGoal] = useState('');
  const running = useStore((s) => s.running);
  const activeSessionId = useStore((s) => s.activeSessionId);
  const workspace = useStore((s) => s.workspace);
  const sessions = useStore((s) => s.sessions);
  const attachments = useStore((s) => s.attachments);
  const addAttachment = useStore((s) => s.addAttachment);
  const removeAttachment = useStore((s) => s.removeAttachment);
  const sendGoal = useStore((s) => s.sendGoal);
  const stopRun = useStore((s) => s.stopRun);
  const createSession = useStore((s) => s.createSession);
  const toast = useStore((s) => s.toast);
  const tabs = useStore((s) => s.tabs);
  const activeTab = useStore((s) => s.activeTab);
  const areaRef = useRef<HTMLTextAreaElement>(null);

  const session = sessions.find((s) => s.id === activeSessionId);
  const openTab = tabs.find((t) => t.path === activeTab) || null;

  useEffect(() => {
    const el = areaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [goal]);

  const submit = () => {
    const text = goal.trim();
    if (!text) return;
    sendGoal(text);
    setGoal('');
  };

  const attachActive = () => {
    if (!openTab) {
      toast('Open a file in the explorer first', 'info');
      return;
    }
    addAttachment({ path: openTab.path, content: openTab.content.slice(0, 20000) });
  };

  if (!session) {
    return (
      <div className="shrink-0 px-3 pb-3 pt-2 text-center text-2xs text-muted">
        {workspace ? (
          <button className="btn btn-primary" onClick={() => void createSession()}>
            Start a session in {workspace}
          </button>
        ) : (
          'Enter a workspace folder above to begin.'
        )}
      </div>
    );
  }

  return (
    <div className="shrink-0 px-3 pb-3 pt-2">
      {attachments.length > 0 && (
        <div className="mb-1.5 flex flex-wrap gap-1.5">
          {attachments.map((file) => (
            <span key={file.path} className="pill bg-raised font-mono text-muted">
              {file.path}
              <button className="text-faint outline-none hover:text-del" onClick={() => removeAttachment(file.path)} title="Remove">
                x
              </button>
            </span>
          ))}
        </div>
      )}
      <div className="rounded-panel bg-raised p-1.5 transition-shadow focus-within:ring-1 focus-within:ring-accent focus-within:shadow-[var(--glow-accent)]">
        <textarea
          ref={areaRef}
          className="max-h-40 w-full resize-none bg-transparent px-2 py-1.5 text-sm leading-[1.6] text-fg outline-none placeholder:text-faint"
          rows={1}
          placeholder={running ? 'The agent is working...' : 'Describe what you want done'}
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              if (!running) submit();
            }
          }}
        />
        <div className="flex items-center gap-1.5 px-1 pb-0.5 pt-1">
          <span className="pill bg-app/60 font-mono text-muted" title="Model">
            {session.model}
          </span>
          <span className="pill bg-app/60 text-muted" title="Mode">
            {session.mode}
          </span>
          <span className="pill bg-app/60 text-muted" title="Approval mode">
            {session.approval_mode.replace('_', ' ')}
          </span>
          <div className="ml-auto flex items-center gap-1.5">
            <button className="icon-btn" onClick={attachActive} title="Attach the file open in the editor as context">
              <Paperclip size={16} strokeWidth={1.5} />
            </button>
            {running ? (
              <span className="rounded-md p-[1.5px]" style={{ backgroundImage: 'var(--agent-grad)' }}>
                <button
                  className="btn h-[25px] rounded-[5px] bg-panel px-2.5 text-fg hover:bg-panel/80"
                  onClick={stopRun}
                  title="Stop the run (Esc)"
                >
                  Stop agent
                </button>
              </span>
            ) : (
              <button className="btn btn-primary" disabled={!goal.trim()} onClick={submit}>
                Send
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Panel
// ---------------------------------------------------------------------------
export default function ChatPanel() {
  const chat = useStore((s) => s.chat);
  const pendingApproval = useStore((s) => s.pendingApproval);
  const pendingQuestion = useStore((s) => s.pendingQuestion);
  const addAttachment = useStore((s) => s.addAttachment);
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickRef = useRef(true);

  useEffect(() => {
    const el = scrollRef.current;
    if (el && stickRef.current) el.scrollTop = el.scrollHeight;
  }, [chat]);

  const attachFromText = (id: string) => {
    const item = chat.find((i) => i.id === id) as AssistantItem | undefined;
    if (!item) return;
    const match = item.text.match(/```[\w-]*\n([\s\S]*?)```/);
    if (match) addAttachment({ path: `assistant-${id}.txt`, content: match[1].slice(0, 20000) });
  };

  return (
    <div className="flex h-full min-h-0 flex-col bg-panel">
      <div
        ref={scrollRef}
        className="min-h-0 flex-1 overflow-y-auto px-3 py-3"
        onScroll={(e) => {
          const el = e.currentTarget;
          stickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60;
        }}
      >
        {chat.length === 0 && (
          <div className="mx-auto mt-10 max-w-[72ch] text-center">
            <div className="font-display text-xl font-semibold tracking-[-0.01em] text-fg">Orbit</div>
            <p className="mt-2 text-sm text-muted">Pick a workspace and tell the agent what to build.</p>
          </div>
        )}

        {chat.map((item, i) => {
          const cont = isAgentStep(chat[i + 1] as ChatItem | undefined);
          const tone = dotTone(item, pendingApproval?.request_id, pendingQuestion?.request_id);

          if (item.kind === 'user') return <UserBubble key={item.id} item={item} />;

          return (
            <TimelineRow key={item.id} cont={cont} tone={tone}>
              {item.kind === 'assistant' && <AssistantRow item={item} onAttach={attachFromText} />}
              {item.kind === 'tool' && <ToolRow item={item} />}
              {item.kind === 'info' && (
                <div
                  className={`my-1 rounded-md border-l-[3px] bg-raised px-2.5 py-1.5 text-xs ${
                    item.tone === 'error' ? 'border-l-del text-del' : item.tone === 'warn' ? 'border-l-warn text-warn' : 'border-l-line text-muted'
                  }`}
                >
                  {item.text}
                </div>
              )}
              {item.kind === 'screenshot' && (
                <div className="my-2">
                  <img src={item.image} alt={item.caption || 'Browser screenshot'} className="max-h-96 rounded-panel border border-line" />
                  {item.caption && <div className="mt-1 text-2xs text-muted">{item.caption}</div>}
                </div>
              )}
              {item.kind === 'plan' && (
                <div className="my-1.5">
                  <PlanPanel content={item.content} tasks={item.tasks} />
                </div>
              )}
              {item.kind === 'question' && (
                <QuestionCard
                  question={item.question}
                  options={item.options}
                  answer={item.answer}
                  pending={pendingQuestion?.request_id === item.requestId}
                />
              )}
              {item.kind === 'approval' && (
                <ApprovalCard
                  request={item.request}
                  decision={item.decision}
                  comment={item.comment}
                  pending={pendingApproval?.request_id === item.requestId}
                />
              )}
            </TimelineRow>
          );
        })}
      </div>

      <Composer />
    </div>
  );
}
