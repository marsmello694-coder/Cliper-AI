import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import fs from 'fs'
import path from 'path'
import { fileURLToPath } from 'url'

const rootDir = path.dirname(fileURLToPath(import.meta.url))
const brand = JSON.parse(fs.readFileSync(path.join(rootDir, 'brand.json'), 'utf-8'))

// PORT is intentionally not the API port. Hosts set PORT for a single public
// port, and using it here pointed the UI proxy at the wrong process.
const BACKEND_PORT = process.env.BACKEND_PORT || '27889'
const FRONTEND_PORT = parseInt(process.env.FRONTEND_PORT || process.env.VITE_PORT || '27888', 10)

function brandHtmlPlugin(): Plugin {
  return {
    name: 'cliper-brand-html',
    transformIndexHtml(html) {
      return html
        .replaceAll('__BRAND_TITLE__', brand.title)
        .replaceAll('__BRAND_DESCRIPTION__', brand.description)
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), brandHtmlPlugin()],
  server: {
    host: '127.0.0.1',
    port: FRONTEND_PORT,
    // Never slide onto the next port. That used to land the UI on the API
    // port (or the API on the UI) and the proxy then reported "backend down".
    strictPort: true,
    watch: {
      ignored: ['**/dist_app/**', '**/dist_installer/**', '**/build/**', '**/venv/**']
    },
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${BACKEND_PORT}`,
        changeOrigin: true,
        timeout: 0,
        proxyTimeout: 0,
        configure: (proxy) => {
          proxy.on('error', (_err, _req, res: any) => {
            if (res && !res.headersSent && typeof res.writeHead === 'function') {
              res.writeHead(503, { 'Content-Type': 'application/json' });
              res.end(JSON.stringify({
                error: `Backend API on port ${BACKEND_PORT} is not running. Start both servers with start.sh, start.bat, or npm run dev. If that port is taken, the launcher prints the port it actually used.`,
                status: 503
              }));
            }
          });
        }
      },
      '/docs': {
        target: `http://127.0.0.1:${BACKEND_PORT}`,
        changeOrigin: true,
      },
      '/redoc': {
        target: `http://127.0.0.1:${BACKEND_PORT}`,
        changeOrigin: true,
      },
      '/openapi.json': {
        target: `http://127.0.0.1:${BACKEND_PORT}`,
        changeOrigin: true,
      },
    }
  }
})
