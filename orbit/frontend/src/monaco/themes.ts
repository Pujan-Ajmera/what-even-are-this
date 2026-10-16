import type * as Monaco from 'monaco-editor';

export function defineThemes(monaco: typeof Monaco): void {
  monaco.editor.defineTheme('orbit-dark', {
    base: 'vs-dark',
    inherit: true,
    rules: [
      { token: 'comment', foreground: '6b7a94', fontStyle: 'italic' },
      { token: 'keyword', foreground: 'c792ea' },
      { token: 'string', foreground: 'a5d6a7' },
      { token: 'number', foreground: 'f78c6c' },
      { token: 'type', foreground: '82aaff' },
    ],
    colors: {
      'editor.background': '#0f131a',
      'editor.foreground': '#c9d3e3',
      'editorLineNumber.foreground': '#3f4a5c',
      'editorLineNumber.activeForeground': '#9aa7bd',
      'editor.selectionBackground': '#264f78',
      'editor.lineHighlightBackground': '#171d26',
      'editorCursor.foreground': '#4c8dff',
      'editorIndentGuide.background1': '#1c232e',
      'editorWidget.background': '#131820',
      'editorGutter.background': '#0f131a',
      'diffEditor.insertedTextBackground': '#2ea04330',
      'diffEditor.removedTextBackground': '#f8514930',
    },
  });

  monaco.editor.defineTheme('orbit-light', {
    base: 'vs',
    inherit: true,
    rules: [],
    colors: {
      'editor.background': '#ffffff',
      'editor.lineHighlightBackground': '#f3f6fb',
    },
  });
}

export function monacoTheme(theme: 'dark' | 'light'): string {
  return theme === 'dark' ? 'orbit-dark' : 'orbit-light';
}
