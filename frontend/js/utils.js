// ── Team Colors ──
let _teamColors = null;

async function loadTeamColors() {
  if (_teamColors) return _teamColors;
  try {
    const resp = await fetch('./assets/team-colors.json');
    _teamColors = await resp.json();
  } catch {
    _teamColors = {};
  }
  return _teamColors;
}

function getTeamColor(abbr, fallback = '#f97316') {
  if (!_teamColors) return fallback;
  return _teamColors[abbr]?.primary || fallback;
}

function getTeamName(abbr) {
  if (!_teamColors) return abbr;
  return _teamColors[abbr]?.name || abbr;
}

// ── Formatting ──
function fmtPct(value) {
  return (value * 100).toFixed(1) + '%';
}

function fmtWinPct(value) {
  return Math.round(value * 100) + '%';
}

function fmtRating(value) {
  return value.toFixed(1);
}

function fmtStat(key, value) {
  if (['efg_pct', 'tov_pct', 'oreb_pct', 'win_pct'].includes(key)) {
    return (value * 100).toFixed(1) + '%';
  }
  if (['net_rating', 'off_rating', 'def_rating'].includes(key)) {
    return value.toFixed(1);
  }
  return value.toFixed(2);
}

// ── Date Formatting ──
function formatToday() {
  return new Date().toLocaleDateString('en-US', {
    weekday: 'long',
    month: 'long',
    day: 'numeric',
    year: 'numeric',
  });
}

function formatRelativeTime(isoString) {
  if (!isoString) return 'never';
  const now = new Date();
  const then = new Date(isoString);
  const diffMs = now - then;
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) return 'just now';
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffH = Math.floor(diffMin / 60);
  if (diffH < 24) return `${diffH}h ago`;
  return then.toLocaleDateString();
}

// ── Escape HTML ──
function esc(str) {
  const d = document.createElement('div');
  d.textContent = String(str);
  return d.innerHTML;
}

// ── Confidence class ──
function confidenceClass(label) {
  return label.toLowerCase();
}

// ── Winner label ──
function winnerLabel(game) {
  if (game.predicted_winner === 'home') return game.home.team_name;
  return game.away.team_name;
}
