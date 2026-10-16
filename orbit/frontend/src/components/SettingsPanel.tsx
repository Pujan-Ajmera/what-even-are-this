/**
 * Settings modal: model/agent tuning, per-tool toggles and a read-only view of
 * the safety rules the backend enforces.
 */

import { useEffect, useState } from 'react';
import { api } from '../api/client';
import { useStore } from '../store/useStore';
import type { Settings } from '../types';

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

  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-black/60 p-4" onClick={() => setSettingsOpen(false)}>
      <div className="card flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center border-b border-ink-600">
          <button className={`tab ${tab === 'agent' ? 'tab-active' : ''}`} onClick={() => setTab('agent')}>
            Agent
          </button>
          <button className={`tab ${tab === 'tools' ? 'tab-active' : ''}`} onClick={() => setTab('tools')}>
            Tools ({tools.filter((t) => t.enabled).length}/{tools.length})
          </button>
          <button className={`tab ${tab === 'safety' ? 'tab-active' : ''}`} onClick={() => setTab('safety')}>
            Safety
          </button>
          <button className="btn btn-ghost ml-auto mr-2" onClick={() => setSettingsOpen(false)}>
            Close
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-auto p-4">
          {!draft && <p className="text-xs text-ink-400">Loading settings...</p>}

          {draft && tab === 'agent' && (
            <div className="space-y-4">
              <label className="block">
                <div className="mb-1 flex items-center justify-between text-xs text-ink-200">
                  <span>Temperature</span>
                  <span className="text-ink-400">{draft.temperature.toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={draft.temperature}
                  onChange={(e) => patch({ temperature: Number(e.target.value) })}
                  className="w-full accent-accent"
                />
                <p className="mt-1 text-[11px] text-ink-400">Lower is more deterministic. 0.1-0.3 suits small coding models.</p>
              </label>

              <label className="block">
                <div className="mb-1 text-xs text-ink-200">Context window (num_ctx)</div>
                <input
                  className="input w-full"
                  type="number"
                  min={1024}
                  max={131072}
                  step={1024}
                  value={draft.num_ctx}
                  onChange={(e) => patch({ num_ctx: Number(e.target.value) || 1024 })}
                />
                <p className="mt-1 text-[11px] text-ink-400">
                  Ollama's context size. Small models do better with 4096-8192. Applied to new sessions.
                </p>
              </label>

              <label className="block">
                <div className="mb-1 text-xs text-ink-200">Max steps per run</div>
                <input
                  className="input w-full"
                  type="number"
                  min={1}
                  max={200}
                  value={draft.max_steps}
                  onChange={(e) => patch({ max_steps: Number(e.target.value) || 1 })}
                />
                <p className="mt-1 text-[11px] text-ink-400">Hard cap on agent iterations before it stops and reports.</p>
              </label>

              <label className="block">
                <div className="mb-1 text-xs text-ink-200">Extra system prompt</div>
                <textarea
                  className="input h-28 w-full resize-none font-mono"
                  value={draft.system_prompt_extra}
                  spellCheck={false}
                  placeholder="Project rules the agent should always follow, e.g. 'Use tabs, prefer pathlib.'"
                  onChange={(e) => patch({ system_prompt_extra: e.target.value })}
                />
              </label>

              {health && (
                <div className="rounded border border-ink-600 bg-ink-850 p-2 text-[11px] text-ink-300">
                  <div>Ollama: {health.ollama_host} {health.ollama_online ? '(online)' : '(offline)'}</div>
                  <div>Default model: <span className="mono">{health.default_model}</span></div>
                  <div>Terminal: {health.terminal_backend} - Browser: {health.browser_available ? 'yes' : 'no'} - Web search: {health.web_search_available ? 'yes' : 'no'}</div>
                </div>
              )}
            </div>
          )}

          {draft && tab === 'tools' && (
            <div>
              <p className="mb-2 text-[11px] text-ink-400">
                Turn tools off to keep them out of the model's tool list. Disabling speeds up small models.
              </p>
              <ul className="divide-y divide-ink-700">
                {tools.map((tool) => {
                  const enabled = !draft.disabled_tools.includes(tool.name);
                  return (
                    <li key={tool.name} className="flex items-start gap-3 py-2">
                      <input type="checkbox" className="mt-1 accent-accent" checked={enabled} onChange={(e) => toggleTool(tool.name, e.target.checked)} />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="mono text-[12px] text-ink-100">{tool.name}</span>
                          {tool.mutating && <span className="chip border-amber-800 text-warn">writes</span>}
                        </div>
                        <div className="text-[11px] text-ink-400">{tool.description}</div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            </div>
          )}

          {tab === 'safety' && (
            <div className="space-y-3 text-[12px] text-ink-200">
              <p className="text-ink-400">
                These rules come from <span className="mono">config.yaml</span>. Commands matching the hard blocklist are
                refused in every approval mode - they cannot be approved, even by you.
              </p>
              {!safety && <p className="text-ink-400">Loading safety rules...</p>}
              {safety && (
                <>
                  <div>
                    <div className="mb-1 text-[11px] uppercase tracking-wider text-ink-400">Never allowed ({safety.hard_blocked_patterns?.length ?? 0})</div>
                    <div className="flex flex-wrap gap-1">
                      {(safety.hard_blocked_patterns || []).map((p: string) => (
                        <span key={p} className="mono chip border-red-900 text-red-200">
                          {p}
                        </span>
                      ))}
                    </div>
                  </div>
                  {['blocked_commands', 'deny_commands', 'allow_commands'].map((key) =>
                    safety[key] && safety[key].length ? (
                      <div key={key}>
                        <div className="mb-1 text-[11px] uppercase tracking-wider text-ink-400">{key.replace(/_/g, ' ')}</div>
                        <div className="flex flex-wrap gap-1">
                          {safety[key].map((p: string) => (
                            <span key={p} className="mono chip">
                              {p}
                            </span>
                          ))}
                        </div>
                      </div>
                    ) : null,
                  )}
                  <p className="text-[11px] text-ink-400">{safety.edge}</p>
                </>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 border-t border-ink-600 px-4 py-2">
          <span className="text-[11px] text-ink-400">Saved settings apply to new sessions; agent tuning is read at run start.</span>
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
