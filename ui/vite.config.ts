// BlackBoard/ui/vite.config.ts
// @ai-rules:
// 1. [Constraint]: Vite configuration definitions.
import process from 'node:process';
import { defineConfig } from 'vite';
import type { ViteDevServer } from 'vite';
import type { IncomingMessage, ServerResponse } from 'node:http';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

const useBackendConfig = process.env.VITE_USE_BACKEND_CONFIG === 'true';

// https://vite.dev/config/
function devAuthMock() {
  return {
    name: 'dev-auth-mock',
    configureServer(server: ViteDevServer) {
      if (useBackendConfig) return;
      server.middlewares.use('/config', (req: IncomingMessage, res: ServerResponse, next: () => void) => {
        if (req.url && req.url !== '/' && !req.url.startsWith('/?')) {
          next();
          return;
        }
        res.setHeader('Content-Type', 'application/json');
        res.end(JSON.stringify({
          contactEmail: '',
          feedbackFormUrl: '',
          appVersion: 'dev',
          auth: { enabled: false },
          trustedProxyEnabled: false,
          loginDisclaimer: '',
          iam: { enabled: false, enforceOnboarding: false },
        }));
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), devAuthMock()],
  // Base path - UI served at root
  base: '/',
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          'vendor-react': ['react', 'react-dom', 'react-router-dom'],
          'vendor-graph': ['@xyflow/react', '@dagrejs/dagre'],
          'vendor-ui': ['lucide-react', 'recharts'],
        },
      },
    },
    chunkSizeWarningLimit: 1800,
  },
  server: {
    proxy: {
      ...(useBackendConfig
        ? {
            '/config': {
              target: 'http://localhost:8000',
              changeOrigin: true,
            },
          }
        : {}),
      '/ws': {
        target: 'ws://localhost:8000',
        ws: true,
      },
      '/topology': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/metrics': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/queue': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/events': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/chat': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      // Reports API -- Vite proxies fetch/XHR only, not HTML page navigations.
      // Browser navigation to /reports serves the SPA; API calls proxy to FastAPI.
      '/reports': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/telemetry': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/auth': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/incidents': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
});
