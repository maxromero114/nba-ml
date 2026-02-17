# NBA Oracle — Game Prediction App

Advanced NBA game winner predictions using a hybrid statistical + ML model. Factors in offensive/defensive ratings, eFG%, pace, recent form, home/away splits, and real-time injury reports.

## Stack
- **Backend**: Python 3.11+ · FastAPI · scikit-learn · httpx · diskcache
- **Frontend**: Vanilla HTML/CSS/JS (no framework)
- **Data**: stats.nba.com (advanced stats) · balldontlie.io (schedule) · NBA injury report PDF

---

## Setup

### 1. Install dependencies
```bash
cd nba-predictor
pip3 install -r backend/requirements.txt
```

### 2. Configure environment
```bash
cp .env.example .env
# Edit .env and add your BALLDONTLIE_API_KEY (free at balldontlie.io)
```

### 3. Seed historical data (one-time, ~15-30 min)
Fetches 3 seasons of NBA game data for ML training.
```bash
python3 scripts/seed_historical.py
```

### 4. Train the ML model (one-time, ~30 seconds)
```bash
python3 scripts/train_model.py
```

### 5. Test that all APIs are working
```bash
python3 scripts/test_fetchers.py
```

### 6. Start the backend
```bash
uvicorn backend.main:app --reload --port 8000
```
API docs available at: http://localhost:8000/docs

### 7. Serve the frontend
```bash
cd frontend
python3 -m http.server 3000
```
Open: http://localhost:3000

---

## How It Works

### Hybrid Prediction Model
1. **Statistical Layer (45%)** — Weighted formula using net rating, defensive rating, eFG%, turnover rate, offensive rebounding, recent form, and home/away splits. Converted to win probability via sigmoid function.
2. **ML Layer (55%)** — GradientBoostingClassifier trained on 3 seasons of historical game outcomes. Uses 27 features including all the above plus matchup-specific differentials.
3. **Blend** — Final win probability = 45% statistical + 55% ML.

### Data Sources
- **stats.nba.com** — Season-long advanced stats for all 30 teams (overall, home split, road split, last 10 games)
- **balldontlie.io** — Today's game schedule
- **NBA official injury report PDF** — Parsed daily, player impact estimated by tier

### Confidence Labels
| Label  | Probability Range | Meaning               |
|--------|-------------------|-----------------------|
| Lean   | 50–57%            | Slight edge, toss-up  |
| Likely | 57–65%            | Meaningful advantage  |
| Strong | 65–75%            | Clear edge            |
| Lock   | 75%+              | High confidence pick  |

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/v1/games/today` | All today's game predictions |
| GET | `/api/v1/games/{id}` | Single game detail |
| POST | `/api/v1/predictions/refresh` | Trigger data refresh |
| GET | `/api/v1/predictions/status` | Pipeline status |
| GET | `/api/v1/predictions/model-info` | ML model info |
| GET | `/api/v1/health` | Liveness check |
| GET | `/api/v1/health/ready` | Readiness check |

---

## Notes

- **stats.nba.com** is unofficial and requires specific request headers. The fetcher handles this automatically, but if data appears empty, the site may have changed their API.
- **Injury data** comes from the NBA's official daily PDF report. If the PDF isn't published yet (early in the day), the app will run without injury data — it won't crash.
- **ML model** falls back to statistical-only if `model.pkl` is not found. Run `train_model.py` first.
- **Rate limiting**: stats.nba.com enforces a 2-second minimum between requests. Don't lower `NBA_STATS_REQUEST_DELAY` below 2.0.
