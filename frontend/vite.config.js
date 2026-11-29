import {defineConfig, loadEnv} from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

export default defineConfig(({mode}) => {
  const target = loadEnv(mode, process.cwd(), '').FASTAPI_URL || 'http://127.0.0.1:3000'
  const proxy = {
    '/api': {target, changeOrigin: true},
    '/ws': {target, ws: true, changeOrigin: true},
    '/static/images': {target, changeOrigin: true},
  }
  return {plugins: [react(), tailwind()], server: {host: true, proxy}, preview: {host: true, proxy}}
})
