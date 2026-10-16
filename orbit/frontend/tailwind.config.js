/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // VS Code-ish dark palette
        ink: {
          900: '#0b0e14',
          850: '#0f131a',
          800: '#131820',
          750: '#171d26',
          700: '#1c232e',
          600: '#242c39',
          500: '#313b4b',
          400: '#48546a',
          300: '#6b7a94',
          200: '#9aa7bd',
          100: '#c9d3e3',
        },
        accent: {
          DEFAULT: '#4c8dff',
          soft: '#2b6cf6',
          dim: '#1e4fa8',
        },
        ok: '#3fb950',
        warn: '#d29922',
        bad: '#f85149',
      },
      fontFamily: {
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      keyframes: {
        'fade-in': { from: { opacity: '0', transform: 'translateY(2px)' }, to: { opacity: '1', transform: 'none' } },
        pulse: { '0%,100%': { opacity: '1' }, '50%': { opacity: '0.45' } },
      },
      animation: {
        'fade-in': 'fade-in 120ms ease-out',
      },
    },
  },
  plugins: [],
};
