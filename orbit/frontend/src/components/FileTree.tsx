import { useEffect, useState } from 'react';
import { useStore } from '../store/useStore';
import type { TreeNode } from '../types';

function Node({ node, depth }: { node: TreeNode; depth: number }) {
  const expanded = useStore((s) => s.expanded.includes(node.path));
  const children = useStore((s) => s.tree[node.path]);
  const activeTab = useStore((s) => s.activeTab);
  const toggleExpand = useStore((s) => s.toggleExpand);
  const openFile = useStore((s) => s.openFile);
  const renameEntry = useStore((s) => s.renameEntry);
  const deleteEntry = useStore((s) => s.deleteEntry);
  const toast = useStore((s) => s.toast);

  const isDir = node.type === 'dir';
  const selected = activeTab === node.path;

  return (
    <div>
      <div
        className={`group flex cursor-pointer items-center gap-1 rounded px-1 py-[3px] text-[12px] ${selected ? 'bg-ink-700 text-ink-100' : 'text-ink-200 hover:bg-ink-800'}`}
        style={{ paddingLeft: 4 + depth * 12 }}
        onClick={() => (isDir ? toggleExpand(node.path) : void openFile(node.path))}
        title={node.path}
      >
        <span className="w-3 shrink-0 text-[10px] text-ink-400">{isDir ? (expanded ? 'v' : '>') : ''}</span>
        <span className={`min-w-0 flex-1 truncate ${isDir ? 'font-medium' : ''}`}>{node.name}</span>
        <span className="hidden shrink-0 gap-0.5 group-hover:flex">
          <button
            className="rounded px-1 text-[10px] text-ink-400 hover:text-accent"
            title="Rename"
            onClick={(e) => {
              e.stopPropagation();
              const next = window.prompt('New path (relative to the workspace)', node.path);
              if (next && next !== node.path) void renameEntry(node.path, next);
            }}
          >
            r
          </button>
          <button
            className="rounded px-1 text-[10px] text-ink-400 hover:text-bad"
            title="Delete"
            onClick={(e) => {
              e.stopPropagation();
              if (!window.confirm(`Delete ${node.path}${isDir ? ' and everything inside it' : ''}?`)) return;
              void deleteEntry(node.path, isDir);
            }}
          >
            x
          </button>
        </span>
      </div>
      {isDir && expanded && (
        <div>
          {!children && <div className="px-2 py-1 text-[11px] text-ink-400" style={{ paddingLeft: 16 + depth * 12 }}>loading...</div>}
          {children && children.length === 0 && (
            <div className="py-1 text-[11px] text-ink-400" style={{ paddingLeft: 16 + depth * 12 }}>
              empty
            </div>
          )}
          {children?.map((child) => (
            <Node key={child.path} node={child} depth={depth + 1} />
          ))}
        </div>
      )}
    </div>
  );
}

export default function FileTree() {
  const tree = useStore((s) => s.tree);
  const workspace = useStore((s) => s.workspace);
  const activeSessionId = useStore((s) => s.activeSessionId);
  const loadTree = useStore((s) => s.loadTree);
  const createEntry = useStore((s) => s.createEntry);
  const [filter, setFilter] = useState('');

  useEffect(() => {
    if (workspace || activeSessionId) void loadTree('.', true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspace, activeSessionId]);

  const root = tree['.'] || [];
  const filtered = filter
    ? root.filter((n) => n.name.toLowerCase().includes(filter.toLowerCase()))
    : root;

  return (
    <div className="flex h-full min-h-0 flex-col bg-ink-850">
      <div className="flex items-center justify-between gap-2 px-3 py-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-300">Explorer</span>
        <div className="flex gap-1">
          <button
            className="btn btn-ghost px-1.5 py-0.5 text-[11px]"
            title="New file"
            onClick={() => {
              const path = window.prompt('New file path (relative to the workspace)');
              if (path) void createEntry(path, false);
            }}
          >
            + file
          </button>
          <button
            className="btn btn-ghost px-1.5 py-0.5 text-[11px]"
            title="New folder"
            onClick={() => {
              const path = window.prompt('New folder path (relative to the workspace)');
              if (path) void createEntry(path, true);
            }}
          >
            + dir
          </button>
          <button className="btn btn-ghost px-1.5 py-0.5 text-[11px]" title="Refresh" onClick={() => void loadTree('.', true)}>
            refresh
          </button>
        </div>
      </div>
      <div className="px-2 pb-2">
        <input className="input w-full" placeholder="Filter top level..." value={filter} onChange={(e) => setFilter(e.target.value)} />
      </div>
      <div className="min-h-0 flex-1 overflow-auto px-1 pb-2">
        {!workspace && !activeSessionId && <p className="px-2 py-2 text-[11px] text-ink-400">Open a workspace folder to browse files.</p>}
        {filtered.map((node) => (
          <Node key={node.path} node={node} depth={0} />
        ))}
      </div>
    </div>
  );
}
