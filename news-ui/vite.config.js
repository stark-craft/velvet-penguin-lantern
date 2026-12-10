import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import { normalizeMount, LEGACY_ROUTE } from './src/shared/deployment.js';

const BACKEND = 'http://127.0.0.1:8000';

const proxyPaths = [
  '/archive', '/crawl', '/latest-briefing', '/briefing', '/train',
  '/not-interested', '/workflow', '/sites', '/history/',
  '/for-you', '/track', '/status', '/analytics', '/profile', '/viewer', '/region', '/voc', '/insight',
  '/access-control', '/scheduler',
  '/gatekeeper', '/trends',
  '/translation',
  '/venture-lens',
  '/internal-content', '/reports', '/jira',
  '/export-ppt', '/export-excel', '/export-word', '/assets',
];

// `/voc` is both a React screen and an API endpoint. Browser navigations must
// reach Vite's SPA fallback, while JSON requests still proxy to FastAPI.
const spaCollisionBypass = (req) => {
  const acceptsHtml = String(req.headers.accept || '').includes('text/html');
  if (req.method === 'GET' && acceptsHtml && /^\/(?:for-you|voc|scheduler|analytics|history)\/?(?:\?|$)/.test(req.url || '')) return '/index.html';
  return undefined;
};

const proxy = Object.fromEntries(
  proxyPaths.map((p) => [
    p,
    {
      target: BACKEND,
      changeOrigin: true,
      ...(['/for-you', '/voc', '/scheduler', '/analytics', '/history/'].includes(p) ? { bypass: spaCollisionBypass } : {}),
      // Preserve the browser's client address for IP-based profile routing.
      // FastAPI accepts this header only because the Vite proxy itself is in
      // TRUSTED_PROXY_IPS; direct clients cannot override their profile.
      xfwd: true,
      ws: false,
      configure: (proxy) => {
        proxy.on('proxyRes', (proxyRes) => {
          proxyRes.headers['cache-control'] = 'no-cache';
          proxyRes.headers['x-accel-buffering'] = 'no';
        });
      },
    },
  ])
);

// Development-only alternate presentation. No Rollup input means no legacy
// standalone entry in the production support build.
function legacyEntry(base) {
  return {
    name: 'techaxis-legacy-dev-entry',
    apply: 'serve',
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        const url = req.url || '';
        const path = url.split('?')[0].replace(/\/+$/, '');
        const legacy = base + LEGACY_ROUTE;
        if (req.method === 'GET' && String(req.headers.accept || '').includes('text/html')
            && (path === legacy || path.startsWith(legacy + '/'))) {
          req.url = legacy + '/index.html';
        }
        next();
      });
    },
  };
}

export default defineConfig(({ command, mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), 'VITE_'), ...process.env };
  const mount = normalizeMount(env.VITE_TECHAXIS_UI_BASE || '/');
  const prefix = normalizeMount(env.VITE_TECHAXIS_API_PREFIX ?? (command === 'build' ? '/techaxis-api' : ''));
  if (command === 'build' && !prefix) throw new Error('A nonempty same-origin API gateway prefix is required for the Sampark production build.');
  if (prefix && (prefix === mount || (mount && mount.startsWith(prefix + '/')))) {
    throw new Error('The API gateway prefix must not contain the frontend mount.');
  }
  return {
    base: mount + '/',
    plugins: [react(), legacyEntry(mount)],
    define: {
      __TECHAXIS_API_PREFIX__: JSON.stringify(prefix),
      __TECHAXIS_REQUIRE_SSO__: JSON.stringify(command === 'build'),
    },
    // Default single index.html input. Legacy HTML is served only by Vite dev.
    server: {
      port: 5173,
      proxy: prefix ? {
        ['^' + prefix.replace(/[.*+?^\x24{}()|[\]\\]/g, '\\$&') + '(?:/|\\?|$)']: {
          target: BACKEND,
          changeOrigin: true,
          rewrite: path => path.slice(prefix.length) || '/',
          xfwd: true,
          ws: false,
        },
      } : proxy,
    },
  };
});
