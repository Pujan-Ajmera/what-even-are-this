/**
 * Settings modal: model/agent tuning, per-tool toggles and a read-only view of
 * the safety rules the backend enforces.
 */

import { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { X } from 'lucide-react';
import { api } from '../api/client';
import { useStore } from '../store/useStore';
import type { Settings } from '../types';

function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <div className="mb-1.5 text-xs font-medium text-fg">{label}</div>
      {children}
      {hint && <p className="mt-1 text-2xs text-muted">{hint}</p>}
    </label>
  );
}

export default function SettingsPanel() {
  const settings = useStore((s) => s.settings);
  const tools = useStore((s) => s.tools);
  const loadTools = useStore((s) => s.loadTools);
  const saveSettings = useStore((s) => s.saveSettings);
  const setSettingsOpen = useStore((s) => s.setSettingsOpen);
  const health = useStore((s) => s.health);

  const [draft, setDraft] = useState<Settings | null>(settings);
  const [safety, setSafety] = useState<any>(null);
  const [tab, setTab] = useState<'agent' | 'tools' | 'safety'>('agent');

  useEffect(() => setDraft(settings), [settings]);
  useEffect(() => {
    void loadTools();
    void api.safety().then(setSafety).catch(() => undefined);
  }, [loadTools]);

  const patch = (value: Partial<Settings>) => setDraft((d) => (d ? { ...d, ...value } : d));

  const toggleTool = (name: string, enabled: boolean) => {
    if (!draft) return;
    const disabled = new Set(draft.disabled_tools);
    if (enabled) disabled.delete(name);
    else disabled.add(name);
    patch({ disabled_tools: [...disabled] });
  };

  const tabClass = (active: boolean) =>
    `h-9 rounded-none px-3 text-xs font-medium outline-none transition-colors duration-150 ${
      active ? 'bg-panel text-fg shadow-[inset_0_2px_0_0_var(--accent)]' : 'text-muted hover:text-fg'
    }`;

  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-black/40 p-4 backdrop-blur-[2px]" onClick={() => setSettingsOpen(false)}>
      <div
        className="animate-pop-in flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-panel bg-raised shadow-popover"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label="Settings"
      >
        <div className="flex items-center gap-0.5 border-b border-line bg-panel pr-2">
          <button className={tabClass(tab === 'agent')} onClick={() => setTab('agent')}>
            Agent
          </button>
          <button className={tabClass(tab === 'tools')} onClick={() => setTab('tools')}>
            Tools ({tools.filter((t) => t.enabled).length}/{tools.length})
          </button>
          <button className={tabClass(tab === 'safety')} onClick={() => setTab('safety')}>
            Safety
          </button>
          <button className="icon-btn ml-auto" onClick={() => setSettingsOpen(false)} title="Close">
            <X size={16} strokeWidth={1.5} />
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-auto p-4">
          {!draft && <p className="text-xs text-muted">Loading settings...</p>}

          {draft && tab === 'agent' && (
            <div className="space-y-5">
              <Field label="Temperature" hint="Lower is more deterministic. 0.1-0.3 suits small coding models.">
                <div className="flex items-center gap-3">
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={draft.temperature}
                    onChange={(e) => patch({ temperature: Number(e.target.value) })}
                    className="w-full accent-accent"
                  />
                  <span className="w-10 shrink-0 text-right text-xs tabular-nums text-muted">{draft.temperature.toFixed(2)}</span>
                </div>
              </Field>

              <Field label="Context window (num_ctx)" hint="Ollama's context size. Small models do better with 4096-8192. Applied to new sessions.">
                <input
                  className="input max-w-[160px]"
                  type="number"
                  min={1024}
                  max={131072}
                  step={1024}
                  value={draft.num_ctx}
                  onChange={(e) => patch({ num_ctx: Number(e.target.value) || 1024 })}
                />
              </Field>

              <Field label="Max steps per run" hint="Hard cap on agent iterations before it stops and reports.">
                <input
                  className="input max-w-[160px]"
                  type="number"
                  min={1}
                  max={200}
                  value={draft.max_steps}
                  onChange={(e) => patch({ max_steps: Number(e.target.value) || 1 })}
                />
              </Field>

              <Field label="Extra system prompt">
                <textarea
                  className="h-28 w-full resize-none rounded-md border border-line bg-app p-2.5 font-mono text-xs leading-[1.55] text-fg outline-none placeholder:text-faint focus:border-accent focus:shadow-[var(--glow-accent)]"
                  value={draft.system_prompt_extra}
                  spellCheck={false}
                  placeholder="Project rules the agent should always follow, e.g. 'Use tabs, prefer pathlib.'"
                  onChange={(e) => patch({ system_prompt_extra: e.target.value })}
                />
              </Field>

              {health && (
                <div className="space-y-1 rounded-md bg-app p-3 text-2xs text-muted">
                  <div>
                    Ollama <span className="font-mono text-fg">{health.ollama_host}</span>{' '}
                    {health.ollama_online ? 'online' : 'offline'}
                  </div>
                  <div>
                    Default model <span className="font-mono text-fg">{health.default_model}</span>
                  </div>
                  <div className="flex flex-wrap gap-x-4 gap-y-0.5">
                    <span>
                      Terminal <span className="font-mono text-fg">{health.terminal_backend}</span>
                    </span>
                    <span>Browser {health.browser_available ? 'available' : 'unavailable'}</span>
                    <span>Web search {health.web_search_available ? 'available' : 'unavailable'}</span>
                  </div>
                </div>
              )}
            </div>
          )}

          {draft && tab === 'tools' && (
            <div>
              <p className="mb-3 text-2xs text-muted">Turn tools off to keep them out of the model's tool list. Disabling speeds up small models.</p>
              <ul className="divide-y divide-line">
                {tools.map((tool) => {
                  const enabled = !draft.disabled_tools.includes(tool.name);
                  return (
                    <li key={tool.name} className="flex items-start gap-3 py-2.5">
                      <input
                        type="checkbox"
                        className="mt-1 h-3.5 w-3.5 accent-accent"
                        checked={enabled}
                        onChange={(e) => toggleTool(tool.name, e.target.checked)}
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs text-fg">{tool.name}</span>
                          {tool.mutating && <span className="pill bg-warn/15 text-warn">writes</span>}
                        </div>
                        <div className="text-2xs text-muted">{tool.description}</div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}

          {tab === 'safety' && (
            <div className="space-y-4 text-xs text-fg">
              <p className="text-muted">
                These rules come from <span className="font-mono">config.yaml</span>. Commands matching the hard blocklist are refused in every
                approval mode - they cannot be approved, even by you.
              </p>
              {!safety && <p className="text-muted">Loading safety rules...</p>}
              {safety && (
                <>
                  <div>
                    <div className="mb-1.5 text-2xs font-medium text-muted">Never allowed ({safety.hard_blocked_patterns?.length ?? 0})</div>
                    <div className="flex flex-wrap gap-1.5">
                      {(safety.hard_blocked_patterns || []).map((p: string) => (
                        <span key={p} className="pill bg-del/15 font-mono text-del">
                          {p}
                        </span>
                      ))}
                    </div>
                  </div>
                  {['blocked_commands', 'deny_commands', 'allow_commands'].map((key) =>
                    safety[key] && safety[key].length ? (
                      <div key={key}>
                        <div className="mb-1.5 text-2xs font-medium text-muted">{key.replace(/_/g, ' ')}</div>
                        <div className="flex flex-wrap gap-1.5">
                          {safety[key].map((p: string) => (
                            <span key={p} className="chip font-mono">
                              {p}
                            </span>
                          ))}
                        </div>
                      </div>
                    ) : null,
                  )}
                  <p className="text-2xs text-muted">{safety.edge}</p>
                </>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 border-t border-line px-4 py-2.5">
          <span className="text-2xs text-muted">Saved settings apply to new sessions; agent tuning is read at run start.</span>
          <button className="btn btn-ghost ml-auto" onClick={() => setDraft(settings)} disabled={!draft}>
            Reset
          </button>
          <button className="btn btn-primary" disabled={!draft} onClick={() => draft && void saveSettings(draft)}>
            Save settings
          </button>
        </div>
      </div>
    </div>
  );
}
