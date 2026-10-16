import type * as Monaco from 'monaco-editor';

/** Editor themes registered from the Orbit tokens. Names: orbit-night / orbit-day. */
export function defineThemes(monaco: typeof Monaco): void {
  monaco.editor.defineTheme('orbit-night', {
    base: 'vs-dark',
    inherit: true,
    rules: [
      { token: 'comment', foreground: '5C6290', fontStyle: 'italic' },
      { token: 'keyword', foreground: 'B79CFF' },
      { token: 'string', foreground: '7FE3C9' },
      { token: 'number', foreground: 'FFC561' },
      { token: 'function', foreground: '7CC4FF' },
      { token: 'type', foreground: 'FF9ACB' },
      { token: 'variable', foreground: 'E7E9F6' },
      { token: 'operator', foreground: '8E94BC' },
    ],
    colors: {
      'editor.background': '#0E1020',
      'editor.foreground': '#E7E9F6',
      'editor.lineHighlightBackground': '#141733',
      'editor.selectionBackground': '#8B6CFF33',
      'editor.inactiveSelectionBackground': '#8B6CFF1F',
      'editorLineNumber.foreground': '#5C6290',
      'editorLineNumber.activeForeground': '#8E94BC',
      'editorCursor.foreground': '#3DE0C5',
      'editorIndentGuide.background1': '#2A2F58',
      'editorIndentGuide.activeBackground1': '#5C6290',
      'editorWidget.background': '#1C2044',
      'editorWidget.border': '#2A2F58',
      'editorGutter.background': '#0E1020',
      'editorWhitespace.foreground': '#2A2F58',
      'scrollbarSlider.background': '#2A2F5899',
      'scrollbarSlider.hoverBackground': '#5C6290cc',
      'scrollbarSlider.activeBackground': '#5C6290',
      'diffEditor.insertedTextBackground': '#5BD99A24',
      'diffEditor.removedTextBackground': '#FF6B8024',
      'diffEditor.insertedLineBackground': '#5BD99A14',
      'diffEditor.removedLineBackground': '#FF6B8014',
    },
  });

  monaco.editor.defineTheme('orbit-day', {
    base: 'vs',
    inherit: true,
    rules: [
      { token: 'comment', foreground: '8A8FB5', fontStyle: 'italic' },
      { token: 'keyword', foreground: '6B4DFF' },
      { token: 'string', foreground: '1F9D63' },
      { token: 'number', foreground: 'B7791F' },
      { token: 'function', foreground: '2B7FD1' },
      { token: 'type', foreground: 'C1388A' },
      { token: 'variable', foreground: '171A36' },
      { token: 'operator', foreground: '5B6190' },
    ],
    colors: {
      'editor.background': '#F6F6FB',
      'editor.foreground': '#171A36',
      'editor.lineHighlightBackground': '#ECEDF8',
      'editor.selectionBackground': '#6B4DFF26',
      'editor.inactiveSelectionBackground': '#6B4DFF14',
      'editorLineNumber.foreground': '#8A8FB5',
      'editorLineNumber.activeForeground': '#5B6190',
      'editorCursor.foreground': '#12B8A0',
      'editorIndentGuide.background1': '#D9DBEE',
      'editorIndentGuide.activeBackground1': '#8A8FB5',
      'editorWidget.background': '#FFFFFF',
      'editorWidget.border': '#D9DBEE',
      'editorGutter.background': '#F6F6FB',
      'editorWhitespace.foreground': '#D9DBEE',
      'diffEditor.insertedTextBackground': '#1F9D6324',
      'diffEditor.removedTextBackground': '#D93A5524',
      'diffEditor.insertedLineBackground': '#1F9D6314',
      'diffEditor.removedLineBackground': '#D93A5514',
    },
  });
}

export function monacoTheme(theme: 'dark' | 'light'): string {
  return theme === 'dark' ? 'orbit-night' : 'orbit-day';
}
