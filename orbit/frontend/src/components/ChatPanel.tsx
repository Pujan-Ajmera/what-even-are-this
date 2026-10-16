/**
 * The chat / transcript panel: assistant output, tool activity, approvals,
 * questions, plans and the goal composer.
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import { useStore } from '../store/useStore';
import Markdown from './Markdown';
import PlanPanel from './PlanPanel';
import type { ApprovalRequest, ChatItem, Task } from '../types';

type AssistantItem = Extract<ChatItem, { kind: 'assistant' }>;
type ToolItem = Extract<ChatItem, { kind: 'tool' }>;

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

// ---------------------------------------------------------------------------
// Small building blocks
// ---------------------------------------------------------------------------
function DiffBlock({ diff }: { diff: string }) {
  const lines = useMemo(() => diff.split('\n'), [diff]);
  if (!diff.trim()) return null;
  return (
    <pre className="mono mt-2 max-h-72 overflow-auto rounded border border-ink-600 bg-ink-900 p-2 text-[11.5px] leading-[1.5]">
      {lines.map((line, idx) => {
        const cls = line.startsWith('+++') || line.startsWith('---')
          ? 'text-ink-300'
          : line.startsWith('+')
            ? 'text-ok'
            : line.startsWith('-')
              ? 'text-bad'
              : line.startsWith('@@')
                ? 'text-accent'
                : 'text-ink-200';
        return (
          <div key={idx} className={cls}>
            {line || ' '}
          </div>
        );
      })}
    </pre>
  );
}

function riskChip(risk?: string) {
  if (!risk || risk === 'safe') return null;
  const tone = risk === 'dangerous' ? 'border-red-800 text-bad' : risk === 'edit' ? 'border-amber-800 text-warn' : 'border-ink-500 text-ink-300';
  return <span className={`chip ${tone}`}>{risk}</span>;
}

function ToolCard({ item }: { item: ToolItem }) {
  const [open, setOpen] = useState(false);
  const status = item.status;
  const dot = status === 'running' ? 'bg-warn animate-pulse' : status === 'error' ? 'bg-bad' : 'bg-ok';
  const result = item.result as Record<string, any> | undefined;
  const filePath = (item.args.path as string) || (result?.path as string) || '';
  const command = (item.args.command as string) || '';
  const summary =
    command ||
    filePath ||
    (item.args.pattern as string) ||
    (item.args.url as string) ||
    (item.args.query as string) ||
    '';

  return (
    <div className={`my-1 rounded-md border bg-ink-800/70 ${status === 'error' ? 'border-red-900/70' : 'border-ink-600'}`}>
      <button className="flex w-full items-center gap-2 px-2.5 py-1.5 text-left" onClick={() => setOpen((v) => !v)}>
        <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${dot}`} />
        <span className="shrink-0 text-[12px] font-medium text-ink-100">{TOOL_LABEL[item.tool] || item.tool}</span>
        {result?.ok === false && <span className="chip border-red-800 text-bad">failed</span>}
        {result?.blocked ? <span className="chip border-red-800 text-bad">blocked</span> : null}
        {result?.rejected ? <span className="chip border-amber-800 text-warn">rejected</span> : null}
        {summary && <span className="mono min-w-0 flex-1 truncate text-[11px] text-ink-300">{summary}</span>}
        <span className="ml-auto shrink-0 text-[10px] text-ink-400">
          {item.durationMs != null ? `${item.durationMs} ms` : ''}
        </span>
        <span className="shrink-0 text-[10px] text-ink-400">{open ? 'v' : '>'}</span>
      </button>

      {open && (
        <div className="border-t border-ink-700 px-2.5 py-2">
          <div className="text-[10px] uppercase tracking-wider text-ink-400">Arguments</div>
          <pre className="mono mt-1 max-h-48 overflow-auto whitespace-pre-wrap break-words rounded bg-ink-900 p-2 text-[11px] text-ink-200">
            {JSON.stringify(item.args, null, 2)}
          </pre>
          {result && (
            <>
              <div className="mt-2 text-[10px] uppercase tracking-wider text-ink-400">Result</div>
              {typeof result.diff === 'string' && result.diff.trim() ? (
                <DiffBlock diff={result.diff} />
              ) : null}
              <pre className="mono mt-1 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded bg-ink-900 p-2 text-[11px] text-ink-200">
                {resultPreview(result)}
              </pre>
            </>
          )}
        </div>
      )}
    </div>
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

function ApprovalCard({ request, decision, comment, pending }: { request: ApprovalRequest; decision?: string; comment?: string; pending: boolean }) {
  const respondApproval = useStore((s) => s.respondApproval);
  const [note, setNote] = useState('');
  const isCommand = request.action === 'run_command';
  const isPlan = request.action === 'plan';
  const verb = isPlan ? 'Approve plan' : request.action.replace(/_/g, ' ');

  if (!pending && decision) {
    const approved = decision === 'approve' || decision === 'approve_always';
    return (
      <div className="my-2 rounded-md border border-ink-600 bg-ink-800/60 px-3 py-2 text-[12px]">
        <span className={approved ? 'text-ok' : 'text-bad'}>
          {approved ? 'Approved' : 'Rejected'}
          {decision === 'approve_always' ? ' (always)' : ''}
        </span>
        <span className="mx-1.5 text-ink-400">-</span>
        <span className="text-ink-200">{verb}</span>
        {request.path && <span className="mono ml-1 text-ink-300">{request.path}</span>}
        {isCommand && request.command && <span className="mono ml-1 text-ink-300">{request.command}</span>}
        {comment && <div className="mt-1 text-ink-400">Note: {comment}</div>}
      </div>
    );
  }

  return (
    <div className="my-2 rounded-md border border-amber-800/70 bg-amber-950/20">
      <div className="flex items-center gap-2 border-b border-amber-900/50 px-3 py-1.5">
        <span className="text-[12px] font-semibold text-amber-200">Approval needed</span>
        <span className="chip">{verb}</span>
        {riskChip(request.risk)}
        {request.reason && <span className="min-w-0 flex-1 truncate text-[11px] text-amber-200/70">{request.reason}</span>}
      </div>

      <div className="px-3 py-2">
        {isPlan && (
          <div className="mb-2">
            <PlanPanel content={request.plan || ''} tasks={(request.tasks as Task[]) || []} title="Proposed plan" compact />
          </div>
        )}

        {isCommand && (
          <div>
            <pre className="mono max-h-40 overflow-auto whitespace-pre-wrap break-words rounded border border-ink-600 bg-ink-900 p-2 text-[12px] text-ink-100">
              {request.command}
            </pre>
            <div className="mt-1 flex flex-wrap gap-3 text-[11px] text-ink-300">
              {request.cwd && <span>cwd: <span className="mono">{request.cwd}</span></span>}
              {request.timeout ? <span>timeout: {request.timeout}s</span> : null}
            </div>
          </div>
        )}

        {!isCommand && !isPlan && request.path && (
          <div className="text-[12px] text-ink-200">
            <span className="mono">{request.path}</span>
            {request.added != null && <span className="ml-2 text-ok">+{request.added}</span>}
            {request.removed != null && <span className="ml-1 text-bad">-{request.removed}</span>}
          </div>
        )}

        {!isPlan && request.diff ? <DiffBlock diff={request.diff} /> : null}

        {request.notes && request.notes.length > 0 && (
          <ul className="mt-2 list-disc space-y-0.5 pl-5 text-[11px] text-amber-200/80">
            {request.notes.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        )}

        <input
          className="input mt-2 w-full"
          placeholder="Optional note for the agent..."
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />

        <div className="mt-2 flex flex-wrap gap-2">
          <button className="btn btn-primary" onClick={() => respondApproval('approve', note.trim() || undefined)}>
            {isPlan ? 'Approve and run' : 'Approve'}
          </button>
          {!isPlan && (
            <button className="btn" onClick={() => respondApproval('approve_always', note.trim() || undefined)} title="Approve now and stop asking for this action">
              Always allow
            </button>
          )}
          <button className="btn btn-danger" onClick={() => respondApproval('reject', note.trim() || undefined)}>
            Reject
          </button>
        </div>
      </div>
    </div>
  );
}

function QuestionCard({
  question,
  options,
  answer,
  pending,
}: {
  question: string;
  options: string[];
  answer?: string;
  pending: boolean;
}) {
  const respondQuestion = useStore((s) => s.respondQuestion);
  const [text, setText] = useState('');

  if (!pending) {
    return (
      <div className="my-2 rounded-md border border-ink-600 bg-ink-800/60 px-3 py-2 text-[12px]">
        <div className="text-ink-300">{question}</div>
        {answer && <div className="mt-1 text-ok">Answer: {answer}</div>}
      </div>
    );
  }

  return (
    <div className="my-2 rounded-md border border-accent-dim bg-accent/5">
      <div className="border-b border-ink-700 px-3 py-1.5 text-[12px] font-semibold text-accent">The agent has a question</div>
      <div className="px-3 py-2">
        <p className="text-[13px] text-ink-100">{question}</p>
        {options.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-2">
            {options.map((option) => (
              <button key={option} className="btn" onClick={() => respondQuestion(option)}>
                {option}
              </button>
            ))}
          </div>
        )}
        <div className="mt-2 flex gap-2">
          <input
            className="input flex-1"
            placeholder="Your answer..."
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
    </div>
  );
}

function AssistantRow({ item, onAttach }: { item: AssistantItem; onAttach?: (path: string) => void }) {
  const [showThinking, setShowThinking] = useState(false);
  return (
    <div className="my-1.5">
      {item.thinking && (
        <div className="mb-1">
          <button className="text-[11px] text-ink-400 hover:text-ink-200" onClick={() => setShowThinking((v) => !v)}>
            {showThinking ? 'hide thinking' : 'show thinking'}
          </button>
          {showThinking && (
            <pre className="mono mt-1 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded border border-ink-700 bg-ink-850 p-2 text-[11px] text-ink-300">
              {item.thinking}
            </pre>
          )}
        </div>
      )}
      <Markdown text={item.text} />
      {item.streaming && <span className="ml-0.5 inline-block h-3.5 w-[7px] animate-pulse bg-accent align-text-bottom" />}
      {onAttach && item.text.includes('```') && (
        <button className="mt-1 text-[11px] text-ink-400 hover:text-accent" onClick={() => onAttach(item.id)}>
          attach code as context
        </button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Composer
// ---------------------------------------------------------------------------
function Composer() {
  const [goal, setGoal] = useState('');
  const running = useStore((s) => s.running);
  const runStatus = useStore((s) => s.runStatus);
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
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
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
      <div className="border-t border-ink-700 p-3 text-center text-[12px] text-ink-400">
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
    <div className="border-t border-ink-700 bg-ink-850 p-2">
      {attachments.length > 0 && (
        <div className="mb-1.5 flex flex-wrap gap-1.5">
          {attachments.map((file) => (
            <span key={file.path} className="chip">
              {file.path}
              <button className="text-ink-400 hover:text-bad" onClick={() => removeAttachment(file.path)}>
                x
              </button>
            </span>
          ))}
        </div>
      )}
      <div className="flex items-end gap-2">
        <textarea
          ref={areaRef}
          className="input min-h-[38px] flex-1 resize-none leading-snug"
          rows={1}
          placeholder={running ? 'The agent is working...' : 'Describe what you want done (Enter to send, Shift+Enter for a new line)'}
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              if (!running) submit();
            }
          }}
        />
        <div className="flex shrink-0 flex-col gap-1">
          <button className="btn btn-ghost px-2 py-1 text-[11px]" onClick={attachActive} title="Attach the file open in the editor as context">
            + file
          </button>
          {running ? (
            <button className="btn btn-danger" onClick={stopRun} title="Stop the run (Esc)">
              Stop
            </button>
          ) : (
            <button className="btn btn-primary" disabled={!goal.trim()} onClick={submit}>
              Send
            </button>
          )}
        </div>
      </div>
      <div className="mt-1 flex items-center justify-between px-0.5 text-[10px] text-ink-400">
        <span>{running ? `status: ${runStatus}` : 'ready'}</span>
        <span>{session.mode} - {session.approval_mode}</span>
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
  const running = useStore((s) => s.running);
  const step = useStore((s) => s.step);
  const maxSteps = useStore((s) => s.maxSteps);
  const usage = useStore((s) => s.usage);
  const runStatus = useStore((s) => s.runStatus);
  const addAttachment = useStore((s) => s.addAttachment);
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickRef = useRef(true);

  useEffect(() => {
    const el = scrollRef.current;
    if (el && stickRef.current) el.scrollTop = el.scrollHeight;
  }, [chat, running]);

  const attachFromText = (id: string) => {
    const item = chat.find((i) => i.id === id) as AssistantItem | undefined;
    if (!item) return;
    const match = item.text.match(/```[\w-]*\n([\s\S]*?)```/);
    if (match) addAttachment({ path: `assistant-${id}.txt`, content: match[1].slice(0, 20000) });
  };

  return (
    <div className="flex h-full min-h-0 flex-col bg-ink-850">
      <div className="flex items-center gap-2 border-b border-ink-700 px-2.5 py-1 text-[11px] text-ink-300">
        <span className={`h-1.5 w-1.5 rounded-full ${running ? 'bg-warn animate-pulse' : 'bg-ok'}`} />
        <span className="capitalize">{runStatus}</span>
        <span className="text-ink-400">step {step}/{maxSteps}</span>
        {usage.tokensPerSecond ? <span className="text-ink-400">{usage.tokensPerSecond.toFixed(1)} tok/s</span> : null}
        {usage.contextTokens ? (
          <span className="ml-auto text-ink-400" title="Approximate context size">
            ctx ~{usage.contextTokens}{usage.numCtx ? `/${usage.numCtx}` : ''}
          </span>
        ) : null}
      </div>

      <div
        ref={scrollRef}
        className="min-h-0 flex-1 overflow-y-auto px-3 py-2"
        onScroll={(e) => {
          const el = e.currentTarget;
          stickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 60;
        }}
      >
        {chat.length === 0 && (
          <div className="mt-6 px-4 text-center text-[12px] text-ink-400">
            <p className="text-ink-200">Say what you want built, fixed or explained.</p>
            <p className="mt-1">
              Orbit is a local agent: it reads and edits files in your workspace, runs commands (with your approval) and
              reports back. Try &quot;list the files and summarise the project&quot;.
            </p>
          </div>
        )}

        {chat.map((item) => {
          switch (item.kind) {
            case 'user':
              return (
                <div key={item.id} className="my-2 flex justify-end">
                  <div className="max-w-[85%] rounded-lg rounded-br-sm bg-accent-soft/90 px-3 py-2 text-[13px] text-white">
                    <div className="whitespace-pre-wrap break-words">{item.text}</div>
                    {item.attachments && item.attachments.length > 0 && (
                      <div className="mt-1 flex flex-wrap gap-1">
                        {item.attachments.map((a) => (
                          <span key={a.path} className="rounded bg-black/25 px-1.5 py-0.5 text-[10px]">
                            {a.path}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              );
            case 'assistant':
              return <AssistantRow key={item.id} item={item} onAttach={attachFromText} />;
            case 'tool':
              return <ToolCard key={item.id} item={item} />;
            case 'info':
              return (
                <div
                  key={item.id}
                  className={`my-1.5 rounded border-l-2 px-2.5 py-1.5 text-[12px] ${
                    item.tone === 'error'
                      ? 'border-bad bg-red-950/30 text-red-200'
                      : item.tone === 'warn'
                        ? 'border-warn bg-amber-950/20 text-amber-200'
                        : 'border-ink-500 bg-ink-800 text-ink-300'
                  }`}
                >
                  {item.text}
                </div>
              );
            case 'screenshot':
              return (
                <div key={item.id} className="my-2">
                  <img src={item.image} alt={item.caption || 'browser screenshot'} className="max-h-96 rounded border border-ink-600" />
                  {item.caption && <div className="mt-1 text-[11px] text-ink-400">{item.caption}</div>}
                </div>
              );
            case 'plan':
              return (
                <div key={item.id} className="my-2">
                  <PlanPanel content={item.content} tasks={item.tasks} />
                </div>
              );
            case 'question':
              return (
                <QuestionCard
                  key={item.id}
                  question={item.question}
                  options={item.options}
                  answer={item.answer}
                  pending={pendingQuestion?.request_id === item.requestId}
                />
              );
            case 'approval':
              return (
                <ApprovalCard
                  key={item.id}
                  request={item.request}
                  decision={item.decision || (pendingApproval?.request_id === item.requestId ? undefined : item.decision)}
                  comment={item.comment}
                  pending={pendingApproval?.request_id === item.requestId}
                />
              );
            default:
              return null;
          }
        })}
      </div>

      <Composer />
    </div>
  );
}
