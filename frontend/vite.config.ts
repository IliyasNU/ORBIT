import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

/** Every icon ships in six weights and the interface uses three: regular, bold and fill. The rest would be half of the icon code. */
const iconWeights = (): Plugin => ({
  name: 'orbit-icon-weights',
  apply: 'build',
  transform(code, id) {
    if (/phosphor-icons\/react\/dist\/defs\/.+\.js$/.test(id)) return { code: code.replace(/^ {2}\[\n {4}"(?:thin|light|duotone)",\n[\s\S]*?^ {2}\],?\n/gm, ''), map: null }
    if (id.includes('/src/') && /weight[=:] ?["'](?:thin|light|duotone)/.test(code)) this.error('Icons are built in the weights regular, bold and fill only')
  },
})

/** Every browser that can run ORBIT reads woff2, so the older copies of the formula fonts stay out. */
const formulaFonts = (): Plugin => ({
  name: 'orbit-formula-fonts',
  enforce: 'pre',
  transform(code, id) {
    if (id.includes('katex') && id.includes('.css')) return { code: code.replace(/,\s*url\([^)]*\.(?:woff|ttf)\)\s*format\((?:"|')?(?:woff|truetype)(?:"|')?\)/g, ''), map: null }
  },
})

const api = process.env.ORBIT_API ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [iconWeights(), formulaFonts(), react(), tailwindcss()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { port: 5173, proxy: { '/api': { target: api, changeOrigin: false } } },
  preview: { port: 4173, proxy: { '/api': { target: api, changeOrigin: false } } },
  build: { target: 'es2022', sourcemap: false, chunkSizeWarningLimit: 900 },
  test: { environment: 'jsdom', globals: true, include: ['src/**/*.test.{ts,tsx}'] },
})
