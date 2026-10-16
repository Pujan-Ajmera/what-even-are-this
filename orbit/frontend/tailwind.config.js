/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ['class', '[data-theme="dark"]'],
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Wired to the CSS variables in src/styles/tokens.css.
        app: 'rgb(var(--bg-rgb) / <alpha-value>)',
        panel: 'rgb(var(--panel-rgb) / <alpha-value>)',
        raised: 'rgb(var(--raised-rgb) / <alpha-value>)',
        line: 'rgb(var(--line-rgb) / <alpha-value>)',
        fg: 'rgb(var(--text-rgb) / <alpha-value>)',
        muted: 'rgb(var(--muted-rgb) / <alpha-value>)',
        faint: 'rgb(var(--faint-rgb) / <alpha-value>)',
        accent: 'rgb(var(--accent-rgb) / <alpha-value>)',
        add: 'rgb(var(--add-rgb) / <alpha-value>)',
        del: 'rgb(var(--del-rgb) / <alpha-value>)',
        warn: 'rgb(var(--warn-rgb) / <alpha-value>)',
        info: 'rgb(var(--info-rgb) / <alpha-value>)',
        stage: 'var(--stage)',
        aurora: {
          a: 'rgb(var(--aurora-a-rgb) / <alpha-value>)',
          b: 'rgb(var(--aurora-b-rgb) / <alpha-value>)',
          c: 'rgb(var(--aurora-c-rgb) / <alpha-value>)',
        },
      },
      fontFamily: {
        sans: ['"Instrument Sans Variable"', 'Instrument Sans', 'system-ui', 'sans-serif'],
        display: ['"Bricolage Grotesque Variable"', 'Bricolage Grotesque', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono Variable"', 'JetBrains Mono', 'ui-monospace', 'Consolas', 'monospace'],
      },
      fontSize: {
        '2xs': ['12px', '1.45'],
        xs: ['13px', '1.5'],
        sm: ['14px', '1.55'],
        base: ['16px', '1.5'],
        lg: ['20px', '1.3'],
        xl: ['28px', '1.15'],
      },
      borderRadius: {
        md: '6px',
        panel: '10px',
        pill: '999px',
      },
      boxShadow: {
        popover: 'var(--shadow-popover)',
      },
      keyframes: {
        'aurora-flow': {
          '0%': { backgroundPosition: '0% 50%' },
          '100%': { backgroundPosition: '200% 50%' },
        },
        'caret-blink': {
          '0%, 45%': { opacity: '1' },
          '55%, 100%': { opacity: '0.15' },
        },
        'pop-in': {
          from: { opacity: '0', transform: 'scale(0.98)' },
          to: { opacity: '1', transform: 'none' },
        },
        'spin-slow': { to: { transform: 'rotate(360deg)' } },
      },
      animation: {
        aurora: 'aurora-flow 3s linear infinite',
        caret: 'caret-blink 1s steps(1, end) infinite',
        'pop-in': 'pop-in 140ms ease-out',
        'spin-slow': 'spin-slow 1s linear infinite',
      },
    },
  },
  plugins: [],
};
