/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        bg: 'var(--bg)',
        surface: 'var(--surface)',
        'surface-muted': 'var(--surface-muted)',
        border: 'var(--border)',
        text: 'var(--text)',
        'text-muted': 'var(--text-muted)',
        primary: 'var(--primary)',
        'primary-hover': 'var(--primary-hover)',
        'primary-soft': 'var(--primary-soft)',
        'primary-border': 'var(--primary-border)',
        emergency: 'var(--emergency)',
        'emergency-bg': 'var(--emergency-bg)',
        'emergency-border': 'var(--emergency-border)',
        warning: 'var(--warning)',
        'warning-bg': 'var(--warning-bg)',
        'warning-border': 'var(--warning-border)',
        success: 'var(--success)',
        focus: 'var(--focus)',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        devanagari: ['"Noto Sans Devanagari"', 'sans-serif'],
        odia: ['"Noto Sans Oriya"', 'sans-serif'],
        bengali: ['"Noto Sans Bengali"', 'sans-serif'],
        telugu: ['"Noto Sans Telugu"', 'sans-serif'],
        tamil: ['"Noto Sans Tamil"', 'sans-serif'],
      },
      maxWidth: {
        tablet: '720px',
        desktop: '760px',
        modal: '560px',
      },
      boxShadow: {
        composer: '0 1px 3px rgba(15, 23, 42, 0.08)',
      },
    },
  },
  plugins: [],
};
