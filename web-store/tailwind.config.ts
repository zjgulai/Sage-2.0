import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: 'class',
  content: [
    './src/**/*.{ts,tsx}',
    './inspector/**/*.{ts,tsx}',
  ],
  theme: {
    backgroundImage: {},
    extend: {
      colors: {
        primary: {
          DEFAULT: 'var(--color-primary)',
          hover: 'var(--color-primary-hover)',
          text: 'var(--color-primary-text)',
        },
        'on-primary': 'var(--color-on-primary)',
        surface: {
          DEFAULT: 'var(--color-surface)',
          soft: 'var(--color-surface-soft)',
          tint: 'var(--color-surface-tint)',
        },
        'on-surface': {
          DEFAULT: 'var(--color-on-surface)',
          muted: 'var(--color-on-surface-muted)',
        },
        border: 'var(--color-border)',
        hero: {
          surface: 'var(--color-hero-surface)',
          text: 'var(--color-on-hero)',
          muted: 'var(--color-on-hero-muted)',
        },
        success: {
          DEFAULT: 'var(--color-success)',
          soft: 'var(--color-success-soft)',
        },
        warning: {
          DEFAULT: 'var(--color-warning)',
          soft: 'var(--color-warning-soft)',
        },
        error: {
          DEFAULT: 'var(--color-error)',
          soft: 'var(--color-error-soft)',
          text: 'var(--color-on-error)',
        },
      },
      borderRadius: {
        sm: 'var(--radius-sm)',
        DEFAULT: 'var(--radius-default)',
        md: 'var(--radius-md)',
        lg: 'var(--radius-lg)',
        xl: 'var(--radius-xl)',
        full: 'var(--radius-full)',
      },
      spacing: {
        xs: 'var(--space-xs)',
        sm: 'var(--space-sm)',
        md: 'var(--space-md)',
        lg: 'var(--space-lg)',
        xl: 'var(--space-xl)',
        '2xl': 'var(--space-2xl)',
        '3xl': 'var(--space-3xl)',
        'page-x': 'var(--space-page-x)',
      },
      boxShadow: {
        'apple-sm': 'var(--shadow-apple-sm)',
        'apple-md': 'var(--shadow-apple-md)',
        'apple-sheet': 'var(--shadow-apple-sheet)',
      },
      fontFamily: {
        sans: [
          '-apple-system',
          'BlinkMacSystemFont',
          '"SF Pro Display"',
          '"SF Pro Text"',
          '"PingFang SC"',
          '"Noto Sans SC"',
          'sans-serif',
        ],
        mono: [
          '"SF Mono"',
          '"JetBrains Mono"',
          'ui-monospace',
          'SFMono-Regular',
          'Menlo',
          'monospace',
        ],
      },
      transitionTimingFunction: {
        spring: 'var(--ease-spring)',
        exit: 'var(--ease-exit)',
      },
    },
  },
  plugins: [],
};

export default config;
