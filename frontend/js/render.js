// NBA team logo URLs via CDN — keyed by abbreviation
const NBA_LOGOS = {
  ATL: 'https://cdn.nba.com/logos/nba/1610612737/global/L/logo.svg',
  BOS: 'https://cdn.nba.com/logos/nba/1610612738/global/L/logo.svg',
  BKN: 'https://cdn.nba.com/logos/nba/1610612751/global/L/logo.svg',
  CHA: 'https://cdn.nba.com/logos/nba/1610612766/global/L/logo.svg',
  CHI: 'https://cdn.nba.com/logos/nba/1610612741/global/L/logo.svg',
  CLE: 'https://cdn.nba.com/logos/nba/1610612739/global/L/logo.svg',
  DAL: 'https://cdn.nba.com/logos/nba/1610612742/global/L/logo.svg',
  DEN: 'https://cdn.nba.com/logos/nba/1610612743/global/L/logo.svg',
  DET: 'https://cdn.nba.com/logos/nba/1610612765/global/L/logo.svg',
  GSW: 'https://cdn.nba.com/logos/nba/1610612744/global/L/logo.svg',
  HOU: 'https://cdn.nba.com/logos/nba/1610612745/global/L/logo.svg',
  IND: 'https://cdn.nba.com/logos/nba/1610612754/global/L/logo.svg',
  LAC: 'https://cdn.nba.com/logos/nba/1610612746/global/L/logo.svg',
  LAL: 'https://cdn.nba.com/logos/nba/1610612747/global/L/logo.svg',
  MEM: 'https://cdn.nba.com/logos/nba/1610612763/global/L/logo.svg',
  MIA: 'https://cdn.nba.com/logos/nba/1610612748/global/L/logo.svg',
  MIL: 'https://cdn.nba.com/logos/nba/1610612749/global/L/logo.svg',
  MIN: 'https://cdn.nba.com/logos/nba/1610612750/global/L/logo.svg',
  NOP: 'https://cdn.nba.com/logos/nba/1610612740/global/L/logo.svg',
  NYK: 'https://cdn.nba.com/logos/nba/1610612752/global/L/logo.svg',
  OKC: 'https://cdn.nba.com/logos/nba/1610612760/global/L/logo.svg',
  ORL: 'https://cdn.nba.com/logos/nba/1610612753/global/L/logo.svg',
  PHI: 'https://cdn.nba.com/logos/nba/1610612755/global/L/logo.svg',
  PHX: 'https://cdn.nba.com/logos/nba/1610612756/global/L/logo.svg',
  POR: 'https://cdn.nba.com/logos/nba/1610612757/global/L/logo.svg',
  SAC: 'https://cdn.nba.com/logos/nba/1610612758/global/L/logo.svg',
  SAS: 'https://cdn.nba.com/logos/nba/1610612759/global/L/logo.svg',
  TOR: 'https://cdn.nba.com/logos/nba/1610612761/global/L/logo.svg',
  UTA: 'https://cdn.nba.com/logos/nba/1610612762/global/L/logo.svg',
  WAS: 'https://cdn.nba.com/logos/nba/1610612764/global/L/logo.svg',
};

function teamLogo(abbr, size = 44) {
  const url = NBA_LOGOS[abbr];
  if (!url) return `<div class="team-logo-fallback" style="width:${size}px;height:${size}px">${esc(abbr)}</div>`;
  return `<img class="team-logo" src="${url}" alt="${esc(abbr)}" width="${size}" height="${size}"
    onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'team-logo-fallback',textContent:'${esc(abbr)}',style:'width:${size}px;height:${size}px'}))" />`;
}

// ── Game Card ──
function buildGameCard(game) {
  const homeProb = Math.round(game.home.win_probability * 100);
  const awayProb = 100 - homeProb;
  const homeColor = getTeamColor(game.home.abbreviation);
  const awayColor = getTeamColor(game.away.abbreviation);
  const confClass = confidenceClass(game.confidence_label);

  const homeWinner = game.predicted_winner === 'home';
  const awayWinner = game.predicted_winner === 'away';

  // Build key factors
  const factorsHtml = (game.key_factors || []).slice(0, 3).map(f => `
    <li class="factor-item">
      <span class="factor-dot ${f.impact}"></span>
      <span>
        <span class="factor-label">${esc(f.factor)}</span>
        <span class="factor-detail"> — ${esc(f.detail)}</span>
      </span>
    </li>
  `).join('');

  // Injury alerts
  const homeInjuries = (game.home.injured_players || []).filter(p =>
    p.status === 'Out' || p.status === 'Doubtful'
  );
  const awayInjuries = (game.away.injured_players || []).filter(p =>
    p.status === 'Out' || p.status === 'Doubtful'
  );
  const injuryAlerts = [...homeInjuries.slice(0, 1).map(p =>
    `<div class="injury-alert">
      <span class="injury-icon">🚨</span>
      <span>${esc(game.home.abbreviation)}: ${esc(p.player_name)} (${esc(p.status)})</span>
    </div>`
  ), ...awayInjuries.slice(0, 1).map(p =>
    `<div class="injury-alert">
      <span class="injury-icon">🚨</span>
      <span>${esc(game.away.abbreviation)}: ${esc(p.player_name)} (${esc(p.status)})</span>
    </div>`
  )].join('');

  const agreeBadge = game.model_agreement
    ? `<span class="agree-badge">Models Agree ✓</span>`
    : `<span class="split-badge">Models Split</span>`;

  return `
    <article class="game-card"
      style="--home-color:${homeColor}; --away-color:${awayColor}"
      data-game-id="${game.game_id}"
      onclick="openModal(${game.game_id})">

      <div class="card-accent"></div>

      <div class="card-header">
        <span class="confidence-badge ${confClass}">${esc(game.confidence_label)}</span>
        <span class="game-time">${esc(game.tip_off_time)}</span>
      </div>

      <div class="matchup-row">
        <div class="team-side home ${homeWinner ? 'winner' : ''}">
          ${teamLogo(game.home.abbreviation, 44)}
          <span class="team-abbr">${esc(game.home.abbreviation)}</span>
          <span class="team-name-full">${esc(game.home.team_name)}</span>
          <span class="win-prob-label">${homeProb}%</span>
        </div>

        <div class="prob-bar-wrap">
          <div class="prob-bar">
            <div class="prob-fill" data-width="${homeProb}" style="width:0%"></div>
          </div>
          <span class="prob-meta">Win Probability</span>
          <span class="vs-sep">vs</span>
        </div>

        <div class="team-side away ${awayWinner ? 'winner' : ''}">
          ${teamLogo(game.away.abbreviation, 44)}
          <span class="team-abbr">${esc(game.away.abbreviation)}</span>
          <span class="team-name-full">${esc(game.away.team_name)}</span>
          <span class="win-prob-label">${awayProb}%</span>
        </div>
      </div>

      <p class="card-headline">"${esc(game.headline)}"</p>

      ${injuryAlerts}

      <ul class="key-factors">${factorsHtml}</ul>

      <div class="card-footer">
        ${agreeBadge}
        <button class="detail-btn" onclick="event.stopPropagation(); openModal(${game.game_id})">
          Full Analysis →
        </button>
      </div>
    </article>
  `;
}

// ── Detail Modal ──
function buildModal(game) {
  const homeProb = Math.round(game.home.win_probability * 100);
  const awayProb = 100 - homeProb;
  const statProb = Math.round(game.statistical_home_prob * 100);
  const mlProb = Math.round(game.ml_home_prob * 100);
  const confClass = confidenceClass(game.confidence_label);
  const winner = game.predicted_winner === 'home' ? game.home : game.away;

  // Stat comparisons
  const statRows = (game.stat_comparisons || []).map(c => {
    const homeWins = c.home_better;
    return `
      <div class="stat-row">
        <span class="home-val ${homeWins ? 'winner' : ''}">${esc(c.home_formatted)}</span>
        <span class="stat-name">${esc(c.stat_name)}</span>
        <span class="away-val ${!homeWins ? 'winner' : ''}">${esc(c.away_formatted)}</span>
      </div>
    `;
  }).join('');

  // All injury entries
  const allInjuries = [
    ...(game.home.injured_players || []).map(p => ({...p, team: game.home.abbreviation})),
    ...(game.away.injured_players || []).map(p => ({...p, team: game.away.abbreviation})),
  ].filter(p => p.status !== 'Available');

  const injurySection = allInjuries.length > 0 ? `
    <div>
      <div class="modal-section-label">Injury Report</div>
      <div class="injury-list">
        ${allInjuries.map(p => `
          <div class="injury-row">
            <span class="injury-player">${esc(p.team)} — ${esc(p.player_name)}</span>
            <span class="injury-status-${p.status.toLowerCase()}">${esc(p.status)}</span>
          </div>
        `).join('')}
      </div>
    </div>
  ` : '';

  return `
    <div class="modal-box" onclick="event.stopPropagation()">
      <div class="card-accent" style="--home-color:${getTeamColor(game.home.abbreviation)}; --away-color:${getTeamColor(game.away.abbreviation)}; height:4px"></div>

      <div class="modal-header">
        <div>
          <div class="modal-matchup">
            ${teamLogo(game.home.abbreviation, 36)}
            <span class="modal-vs">vs</span>
            ${teamLogo(game.away.abbreviation, 36)}
            <span class="confidence-badge ${confClass}" style="margin-left:0.25rem">${esc(game.confidence_label)}</span>
          </div>
          <div class="modal-title">
            ${esc(game.home.team_name)} vs ${esc(game.away.team_name)}
          </div>
          <div class="modal-subtitle">
            ${esc(game.game_date)} · ${esc(game.tip_off_time)} · Predicted winner: <strong style="color:var(--text-1)">${esc(winner.team_name)}</strong> (${homeProb > 50 ? homeProb : awayProb}%)
          </div>
        </div>
        <button class="modal-close" onclick="closeModal()">✕</button>
      </div>

      <div class="modal-body">

        <!-- Narrative -->
        <div>
          <div class="modal-section-label">Analysis</div>
          <div class="narrative-block">${esc(game.narrative)}</div>
        </div>

        <!-- Model Scores -->
        <div>
          <div class="modal-section-label">Model Breakdown — ${esc(winner.team_name)} Win Probability</div>
          <div class="model-scores">
            <div class="model-score-card">
              <div class="model-score-label">📊 Statistical Model</div>
              <div class="model-score-value">
                ${game.predicted_winner === 'home' ? statProb : 100 - statProb}%
                <span>confidence</span>
              </div>
            </div>
            <div class="model-score-card">
              <div class="model-score-label">🤖 ML Model</div>
              <div class="model-score-value">
                ${game.predicted_winner === 'home' ? mlProb : 100 - mlProb}%
                <span>confidence</span>
              </div>
            </div>
          </div>
          <div style="margin-top:0.5rem; font-size:0.73rem; color:var(--text-4)">
            ${game.model_agreement
              ? '✓ Both models agree on this pick.'
              : '⚠ Models disagree — treat as a lower-confidence pick.'}
          </div>
        </div>

        <!-- Stat Comparison -->
        <div>
          <div class="modal-section-label">Stats — ${esc(game.home.abbreviation)} vs ${esc(game.away.abbreviation)}</div>
          <div class="stat-table">
            <div class="stat-table-header">
              <span class="col-home">${esc(game.home.abbreviation)}</span>
              <span class="col-stat">Stat</span>
              <span class="col-away">${esc(game.away.abbreviation)}</span>
            </div>
            ${statRows}
          </div>
        </div>

        <!-- Defensive + Pace Matchup -->
        <div>
          <div class="modal-section-label">Matchup Details</div>
          <div class="matchup-detail-block">
            <div class="matchup-detail-item">
              <div class="matchup-detail-title">🛡 Defensive Matchup</div>
              <div class="matchup-detail-text">${esc(game.defensive_matchup)}</div>
            </div>
            <div class="matchup-detail-item">
              <div class="matchup-detail-title">⚡ Pace & Tempo</div>
              <div class="matchup-detail-text">${esc(game.pace_narrative)}</div>
            </div>
          </div>
        </div>

        <!-- Injuries -->
        ${injurySection}

      </div>
    </div>
  `;
}

// ── Render games to grid ──
function renderGames(games) {
  const grid = document.getElementById('game-grid');
  const empty = document.getElementById('empty-state');

  if (!games || games.length === 0) {
    grid.innerHTML = '';
    empty.classList.add('active');
    return;
  }

  empty.classList.remove('active');
  grid.innerHTML = games.map(buildGameCard).join('');

  // Animate probability bars after paint
  requestAnimationFrame(() => {
    setTimeout(() => {
      document.querySelectorAll('.prob-fill').forEach(el => {
        el.style.width = el.dataset.width + '%';
      });
    }, 100);
  });
}
