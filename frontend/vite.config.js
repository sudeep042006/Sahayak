import {defineConfig, loadEnv} from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

export default defineConfig(({mode}) => {
  const target = loadEnv(mode, process.cwd(), '').FASTAPI_URL || 'http://127.0.0.1:3000'
  const proxy = {'/api': target, '/static/images': target}
  return {plugins: [react(), tailwind()], server: {proxy}, preview: {proxy}}
})
