// Auto-detect backend URL: use env variable injected at build time,
// or fall back to same-origin (when backend serves frontend too),
// or localhost for local dev.
const API_BASE = (() => {
  // If a global BACKEND_URL is set (injected by deployment), use it
  if (typeof BACKEND_URL !== 'undefined' && BACKEND_URL) return BACKEND_URL + '/api/v1';
  // If we're on localhost, use local backend
  if (location.hostname === 'localhost' || location.hostname === '127.0.0.1') {
    return 'http://localhost:8000/api/v1';
  }
  // Otherwise assume same origin (Railway serves both on one dyno)
  return '/api/v1';
})();

async function apiFetch(path, options = {}) {
  const resp = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(`API error ${resp.status}: ${text}`);
  }
  return resp.json();
}

const api = {
  getTodaysGames: (forceRefresh = false) => {
    const qs = forceRefresh ? '?force_refresh=true' : '';
    return apiFetch(`/games/today${qs}`);
  },

  getGame: (gameId) => apiFetch(`/games/${gameId}`),

  refreshPredictions: () => apiFetch('/predictions/refresh', { method: 'POST' }),

  getPipelineStatus: () => apiFetch('/predictions/status'),

  getModelInfo: () => apiFetch('/predictions/model-info'),

  getHealth: () => apiFetch('/health'),

  getReadiness: () => apiFetch('/health/ready'),
};
