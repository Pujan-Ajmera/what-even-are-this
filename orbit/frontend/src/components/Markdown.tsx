/**
 * Markdown renderer used for assistant messages, plans, artifacts and the
 * walkthrough. Code blocks are highlighted with Prism; inline code and tables
 * pick up the app's ink palette so both themes stay readable.
 */

import { memo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { oneDark, oneLight } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { useStore } from '../store/useStore';

const MONO = 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';

function components(dark: boolean): Record<string, unknown> {
  function heading(tag: keyof JSX.IntrinsicElements, cls: string) {
    return ({ node, children, ...rest }: any) => {
      const Tag = tag as any;
      return (
        <Tag className={cls} {...rest}>
          {children}
        </Tag>
      );
    };
  }

  return {
    h1: heading('h1', 'mb-2 mt-4 text-base font-semibold text-ink-100 first:mt-0'),
    h2: heading('h2', 'mb-1.5 mt-4 text-[15px] font-semibold text-ink-100 first:mt-0'),
    h3: heading('h3', 'mb-1 mt-3 text-[13px] font-semibold uppercase tracking-wide text-ink-200 first:mt-0'),
    h4: heading('h4', 'mb-1 mt-2 text-[13px] font-semibold text-ink-200'),
    p: ({ node, children, ...rest }: any) => (
      <p className="my-1.5 whitespace-pre-wrap break-words" {...rest}>
        {children}
      </p>
    ),
    ul: ({ node, children, ...rest }: any) => (
      <ul className="my-1.5 list-disc space-y-0.5 pl-5" {...rest}>
        {children}
      </ul>
    ),
    ol: ({ node, children, ...rest }: any) => (
      <ol className="my-1.5 list-decimal space-y-0.5 pl-5" {...rest}>
        {children}
      </ol>
    ),
    li: ({ node, children, ...rest }: any) => (
      <li className="marker:text-ink-400" {...rest}>
        {children}
      </li>
    ),
    blockquote: ({ node, children, ...rest }: any) => (
      <blockquote className="my-2 border-l-2 border-ink-500 pl-3 text-ink-300" {...rest}>
        {children}
      </blockquote>
    ),
    hr: ({ node, ...rest }: any) => <hr className="my-3 border-ink-700" {...rest} />,
    strong: ({ node, children, ...rest }: any) => (
      <strong className="font-semibold text-ink-50" {...rest}>
        {children}
      </strong>
    ),
    a: ({ node, children, ...rest }: any) => (
      <a className="text-accent underline decoration-accent/40 hover:decoration-accent" target="_blank" rel="noreferrer" {...rest}>
        {children}
      </a>
    ),
    table: ({ node, children, ...rest }: any) => (
      <div className="my-2 overflow-x-auto">
        <table className="w-full border-collapse text-[12px]" {...rest}>
          {children}
        </table>
      </div>
    ),
    th: ({ node, children, ...rest }: any) => (
      <th className="border border-ink-600 bg-ink-750 px-2 py-1 text-left font-semibold" {...rest}>
        {children}
      </th>
    ),
    td: ({ node, children, ...rest }: any) => (
      <td className="border border-ink-600 px-2 py-1 align-top" {...rest}>
        {children}
      </td>
    ),
    pre: ({ children }: any) => <>{children}</>,
    code: ({ node, className, children, ...rest }: any) => {
      const match = /language-(\w+)/.exec(className || '');
      const raw = String(children ?? '');
      const block = Boolean(match) || raw.includes('\n');
      if (!block) {
        return (
          <code className="rounded bg-ink-700 px-1 py-[1px] font-mono text-[12px] text-ink-100" {...rest}>
            {children}
          </code>
        );
      }
      return (
        <SyntaxHighlighter
          language={match ? match[1] : 'text'}
          style={dark ? oneDark : oneLight}
          PreTag="div"
          customStyle={{
            margin: '0.5rem 0',
            borderRadius: 6,
            padding: '0.6rem 0.75rem',
            fontSize: 12,
            background: dark ? '#0b0e14' : '#f6f8fa',
            border: `1px solid ${dark ? '#242c39' : '#e2e8f0'}`,
          }}
          codeTagProps={{ style: { fontFamily: MONO, fontSize: 12 } }}
        >
          {raw.replace(/\n$/, '')}
        </SyntaxHighlighter>
      );
    },
  };
}

function MarkdownImpl({ text, className }: { text: string; className?: string }) {
  const theme = useStore((s) => s.theme);
  if (!text) return null;
  return (
    <div className={`md break-words text-[13px] leading-relaxed text-ink-100 ${className ?? ''}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components(theme === 'dark') as any}>
        {text}
      </ReactMarkdown>
    </div>
  );
}

export default memo(MarkdownImpl);
