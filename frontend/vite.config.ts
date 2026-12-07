import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/ · tests: https://vitest.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: {
    // Component tests run in jsdom (a browser DOM in Node); `npm test` runs every src/**/*.test.ts(x) once.
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    // Console output (e.g. the app's own log lines, src/log.ts) is shown only for failing tests.
    silent: 'passed-only',
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/main.tsx', 'src/test/**', 'src/**/*.test.{ts,tsx}', 'src/**/*.d.ts'],
      reporter: ['text-summary', 'text', 'html'],
      // Same bar as the Python tests (AC-09, decisions.md D-010 / D-050): CI fails below 60 %.
      thresholds: { lines: 60, statements: 60, functions: 60, branches: 60 },
    },
  },
})
