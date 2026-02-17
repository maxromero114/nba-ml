// ── Global state ──
let allGames = [];
let currentGameId = null;

// ── DOM refs ──
const loadingEl   = document.getElementById('loading-state');
const errorEl     = document.getElementById('error-state');
const emptyEl     = document.getElementById('empty-state');
const gridEl      = document.getElementById('game-grid');
const modalEl     = document.getElementById('detail-modal');
const statusDotEl = document.getElementById('status-dot');
const statusTextEl= document.getElementById('status-text');
const dateBadgeEl = document.getElementById('date-badge');
const refreshBtn  = document.getElementById('refresh-btn');

// ── Init ──
async function init() {
  await loadTeamColors();
  dateBadgeEl.textContent = formatToday();
  await loadGames();
}

// ── Load games ──
async function loadGames(forceRefresh = false) {
  setLoading(true);
  setError(null);

  try {
    allGames = await api.getTodaysGames(forceRefresh);
    renderGames(allGames);
    observeCards();
    await updateStatus();
  } catch (err) {
    setError('Could not connect to the prediction server. Make sure the backend is running on port 8000.');
    console.error(err);
  } finally {
    setLoading(false);
  }
}

// ── Status ──
async function updateStatus() {
  try {
    const status = await api.getPipelineStatus();
    const dot = statusDotEl;
    const text = statusTextEl;

    dot.className = 'status-dot';
    if (status.status === 'ok') {
      dot.classList.add(''); // green by default
      const rel = formatRelativeTime(status.last_updated);
      text.textContent = `${status.game_count} game${status.game_count !== 1 ? 's' : ''} today · Updated ${rel}`;
    } else if (status.status === 'stale') {
      dot.classList.add('stale');
      text.textContent = `Data may be stale · ${status.message}`;
    } else if (status.status === 'no_games_today') {
      text.textContent = 'No NBA games today';
    } else if (status.status === 'error') {
      dot.classList.add('error');
      text.textContent = `Error: ${status.message}`;
    } else {
      text.textContent = status.message || 'Ready';
    }
  } catch {
    statusTextEl.textContent = 'Status unavailable';
  }
}

// ── Refresh ──
async function handleRefresh() {
  refreshBtn.classList.add('spinning');
  refreshBtn.disabled = true;

  try {
    // Post refresh request
    await api.refreshPredictions();

    // Wait a moment for background task, then reload
    await new Promise(r => setTimeout(r, 3000));
    await loadGames(true);
  } catch (err) {
    setError('Refresh failed: ' + err.message);
  } finally {
    refreshBtn.classList.remove('spinning');
    refreshBtn.disabled = false;
  }
}

refreshBtn.addEventListener('click', handleRefresh);

// ── Modal ──
function openModal(gameId) {
  const game = allGames.find(g => g.game_id === gameId);
  if (!game) return;

  currentGameId = gameId;
  modalEl.innerHTML = buildModal(game);
  modalEl.classList.add('active');
  document.body.style.overflow = 'hidden';
}

function closeModal() {
  modalEl.classList.remove('active');
  modalEl.innerHTML = '';
  document.body.style.overflow = '';
  currentGameId = null;
}

// Close modal on overlay click
modalEl.addEventListener('click', (e) => {
  if (e.target === modalEl) closeModal();
});

// Close on Escape
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closeModal();
});

// ── UI helpers ──
function setLoading(on) {
  loadingEl.classList.toggle('active', on);
  if (on) gridEl.innerHTML = '';
}

function setError(msg) {
  if (msg) {
    errorEl.textContent = msg;
    errorEl.classList.add('active');
  } else {
    errorEl.classList.remove('active');
    errorEl.textContent = '';
  }
}

// ── Boot ──
init();
