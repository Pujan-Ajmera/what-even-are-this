/**
 * Markdown renderer used for assistant messages, plans, artifacts and the
 * walkthrough. Headings use Bricolage, body copy uses Instrument Sans and code
 * picks up the JetBrains Mono tokens. Code blocks are highlighted with a small
 * Prism palette that matches the app in both themes.
 */

import { Children, memo } from 'react';
import type { CSSProperties } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { Check } from 'lucide-react';
import { useStore } from '../store/useStore';

const MONO = '"JetBrains Mono Variable", "JetBrains Mono", ui-monospace, Consolas, monospace';

/** Prism tokens mapped onto the Orbit palette. */
function prismPalette(dark: boolean): Record<string, CSSProperties> {
  const c = dark
    ? { comment: '#5C6290', string: '#7FE3C9', number: '#FFC561', keyword: '#B79CFF', func: '#7CC4FF', type: '#FF9ACB', punct: '#8E94BC', text: '#E7E9F6', bg: '#0E1020' }
    : { comment: '#8A8FB5', string: '#1F9D63', number: '#B7791F', keyword: '#6B4DFF', func: '#2B7FD1', type: '#C1388A', punct: '#5B6190', text: '#171A36', bg: '#F0F0F8' };

  return {
    'code[class*="language-"]': { color: c.text, background: 'none', fontFamily: MONO, fontSize: '13px', lineHeight: 1.55, fontVariantLigatures: 'contextual common-ligatures' },
    'pre[class*="language-"]': { color: c.text, background: c.bg, margin: 0, padding: '10px 12px', borderRadius: 6, fontSize: 13, lineHeight: 1.55, overflow: 'auto' },
    comment: { color: c.comment, fontStyle: 'italic' },
    prolog: { color: c.comment },
    doctype: { color: c.comment },
    cdata: { color: c.comment },
    punctuation: { color: c.punct },
    property: { color: c.number },
    tag: { color: c.keyword },
    boolean: { color: c.number },
    number: { color: c.number },
    constant: { color: c.number },
    symbol: { color: c.number },
    deleted: { color: '#FF6B80' },
    selector: { color: c.string },
    'attr-name': { color: c.number },
    string: { color: c.string },
    char: { color: c.string },
    builtin: { color: c.string },
    inserted: { color: c.string },
    operator: { color: c.punct },
    entity: { color: c.punct },
    url: { color: c.punct },
    atrule: { color: c.keyword },
    'attr-value': { color: c.string },
    keyword: { color: c.keyword },
    function: { color: c.func },
    'class-name': { color: c.type },
    regex: { color: c.type },
    important: { color: c.type },
    variable: { color: c.type },
  };
}

function MarkdownImpl({ text, className }: { text: string; className?: string }) {
  const theme = useStore((s) => s.theme);
  const dark = theme === 'dark';
  if (!text) return null;

  const palette = prismPalette(dark);

  const components = {
    h1: (props: any) => <h1 className="mb-2 mt-4 font-display text-base font-semibold text-fg first:mt-0" {...props} />,
    h2: (props: any) => <h2 className="mb-1.5 mt-4 font-display text-sm font-semibold text-fg first:mt-0" {...props} />,
    h3: (props: any) => <h3 className="mb-1 mt-3 font-display text-xs font-semibold text-fg first:mt-0" {...props} />,
    h4: (props: any) => <h4 className="mb-1 mt-2 text-xs font-semibold text-muted" {...props} />,
    p: (props: any) => <p className="my-1.5 whitespace-pre-wrap break-words" {...props} />,
    ul: ({ className, ...props }: any) => (
      <ul
        className={
          className?.includes('contains-task-list')
            ? 'my-1.5 list-none space-y-1 pl-0'
            : 'my-1.5 list-disc space-y-0.5 pl-5'
        }
        {...props}
      />
    ),
    ol: (props: any) => <ol className="my-1.5 list-decimal space-y-0.5 pl-5" {...props} />,
    // A checked GFM task item gets the same "dimmed" treatment as the plan
    // checklist; the checkbox itself is drawn by the `input` mapping below.
    li: ({ className, children, ...props }: any) => {
      const task = typeof className === 'string' && className.includes('task-list-item');
      const done = task && Children.toArray(children).some((child: any) => child?.props?.checked === true);
      return (
        <li className={`marker:text-faint ${done ? 'text-muted' : ''}`} {...props}>
          {children}
        </li>
      );
    },
    // GFM task lists render a disabled checkbox; draw it in the app's own style.
    input: ({ checked }: any) =>
      checked ? (
        <span className="mr-1.5 inline-grid h-3.5 w-3.5 translate-y-[2px] place-items-center rounded-[4px] border border-add bg-add text-white">
          <Check size={10} strokeWidth={3} />
        </span>
      ) : (
        <span className="mr-1.5 inline-block h-3.5 w-3.5 translate-y-[2px] rounded-[4px] border border-line" />
      ),
    blockquote: (props: any) => <blockquote className="my-2 border-l-2 border-line pl-3 text-muted" {...props} />,
    hr: (props: any) => <hr className="my-3 border-line" {...props} />,
    strong: (props: any) => <strong className="font-semibold text-fg" {...props} />,
    a: (props: any) => <a className="text-accent underline decoration-accent/40 hover:decoration-accent" target="_blank" rel="noreferrer" {...props} />,
    table: (props: any) => (
      <div className="my-2 overflow-x-auto">
        <table className="w-full border-collapse text-xs" {...props} />
      </div>
    ),
    th: (props: any) => <th className="border border-line bg-raised px-2 py-1 text-left font-semibold text-fg" {...props} />,
    td: (props: any) => <td className="border border-line px-2 py-1 align-top" {...props} />,
    pre: ({ children }: any) => <>{children}</>,
    code: ({ className: codeClass, children, ...rest }: any) => {
      const match = /language-(\w+)/.exec(codeClass || '');
      const raw = String(children ?? '');
      const block = Boolean(match) || raw.includes('\n');
      if (!block) {
        return (
          <code className="rounded bg-raised px-1 py-[1px] font-mono text-[12px] text-fg" {...rest}>
            {children}
          </code>
        );
      }
      return (
        <SyntaxHighlighter language={match ? match[1] : 'text'} style={palette as any} PreTag="div" customStyle={{ margin: '0.5rem 0' }}>
          {raw.replace(/\n$/, '')}
        </SyntaxHighlighter>
      );
    },
  };

  return (
    <div className={`md break-words text-sm leading-[1.6] text-fg ${className ?? ''}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components as any}>
        {text}
      </ReactMarkdown>
    </div>
  );
}

export default memo(MarkdownImpl);
