import { useEffect, useState } from 'react';
import { ChevronRight, FilePlus, FolderPlus, Pencil, RefreshCw, Trash2 } from 'lucide-react';
import { useStore } from '../store/useStore';
import type { TreeNode } from '../types';

function Node({ node }: { node: TreeNode }) {
  const expanded = useStore((s) => s.expanded.includes(node.path));
  const children = useStore((s) => s.tree[node.path]);
  const activeTab = useStore((s) => s.activeTab);
  const toggleExpand = useStore((s) => s.toggleExpand);
  const openFile = useStore((s) => s.openFile);
  const renameEntry = useStore((s) => s.renameEntry);
  const deleteEntry = useStore((s) => s.deleteEntry);

  const isDir = node.type === 'dir';
  const selected = activeTab === node.path;

  return (
    <div>
      <div
        className={`group flex h-7 cursor-pointer items-center gap-1.5 rounded-md pr-1 text-xs ${
          selected ? 'bg-accent/18 text-fg' : 'text-muted hover:bg-raised hover:text-fg'
        }`}
        style={{ paddingLeft: 6 }}
        onClick={() => (isDir ? toggleExpand(node.path) : void openFile(node.path))}
        title={node.path}
      >
        {isDir ? (
          <ChevronRight
            size={13}
            strokeWidth={1.5}
            className={`shrink-0 text-faint transition-transform duration-150 ${expanded ? 'rotate-90' : ''}`}
          />
        ) : (
          <span className="w-[13px] shrink-0" />
        )}
        <span className={`min-w-0 flex-1 truncate ${isDir ? 'font-medium text-fg' : ''}`}>{node.name}</span>
        <span className="hidden shrink-0 items-center group-hover:flex">
          <button
            className="icon-btn h-6 w-6"
            title="Rename"
            onClick={(e) => {
              e.stopPropagation();
              const next = window.prompt('New path (relative to the workspace)', node.path);
              if (next && next !== node.path) void renameEntry(node.path, next);
            }}
          >
            <Pencil size={13} strokeWidth={1.5} />
          </button>
          <button
            className="icon-btn h-6 w-6 hover:text-del"
            title="Delete"
            onClick={(e) => {
              e.stopPropagation();
              if (!window.confirm(`Delete ${node.path}${isDir ? ' and everything inside it' : ''}?`)) return;
              void deleteEntry(node.path, isDir);
            }}
          >
            <Trash2 size={13} strokeWidth={1.5} />
          </button>
        </span>
      </div>
      {isDir && expanded && (
        <div className="ml-[13px] border-l border-line/50">
          {!children && <div className="px-2 py-1 text-2xs text-muted">Loading...</div>}
          {children && children.length === 0 && <div className="px-2 py-1 text-2xs text-muted">Empty</div>}
          {children?.map((child) => (
            <div key={child.path} className="pl-1.5">
              <Node node={child} />
            </div>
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
  const filtered = filter ? root.filter((n) => n.name.toLowerCase().includes(filter.toLowerCase())) : root;

  return (
    <div className="flex h-full min-h-0 flex-col bg-panel">
      <div className="flex h-8 shrink-0 items-center justify-between gap-2 px-2.5">
        <span className="text-xs font-medium text-fg">Files</span>
        <div className="flex items-center gap-0.5">
          <button
            className="icon-btn"
            title="New file"
            onClick={() => {
              const path = window.prompt('New file path (relative to the workspace)');
              if (path) void createEntry(path, false);
            }}
          >
            <FilePlus size={16} strokeWidth={1.5} />
          </button>
          <button
            className="icon-btn"
            title="New folder"
            onClick={() => {
              const path = window.prompt('New folder path (relative to the workspace)');
              if (path) void createEntry(path, true);
            }}
          >
            <FolderPlus size={16} strokeWidth={1.5} />
          </button>
          <button className="icon-btn" title="Refresh" onClick={() => void loadTree('.', true)}>
            <RefreshCw size={16} strokeWidth={1.5} />
          </button>
        </div>
      </div>
      <div className="px-2.5 pb-2">
        <input className="input" placeholder="Filter top level" value={filter} onChange={(e) => setFilter(e.target.value)} />
      </div>
      <div className="min-h-0 flex-1 overflow-auto px-1.5 pb-2">
        {!workspace && !activeSessionId && <p className="px-1 py-1 text-2xs text-muted">Open a workspace folder to browse files.</p>}
        {filtered.map((node) => (
          <Node key={node.path} node={node} />
        ))}
      </div>
    </div>
  );
}
