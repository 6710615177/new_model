# HSH Gold Bot · Monitoring Dashboard

A decoupled **FastAPI** (Python) + **React** (JavaScript) web dashboard that replaces
the CLI terminal monitor with a real-time, professional dark-mode UI.

```
gold-dashboard/
├── backend/          ← FastAPI server
│   ├── main.py
│   └── requirements.txt
└── frontend/         ← React (Vite + Tailwind + Recharts)
    ├── index.html
    ├── vite.config.js
    ├── tailwind.config.js
    └── src/
        ├── App.jsx
        ├── index.css
        ├── main.jsx
        ├── hooks/
        │   └── useData.js        ← polling hooks
        └── components/
            ├── Header.jsx
            ├── MetricCard.jsx
            ├── NAVChart.jsx
            ├── TradeHistoryTable.jsx
            └── MoEPanel.jsx
```

---

## Architecture

```
┌─────────────────────────┐          HTTP/JSON          ┌──────────────────────────┐
│     React Frontend       │  ◄────────────────────────►  │     FastAPI Backend       │
│  (Vite dev server :5173) │   GET /api/metrics          │   (uvicorn :8000)         │
│                          │   GET /api/history          │                           │
│  • NAV Area Chart        │                             │  • Reads live_gold_log.json│
│  • 4 Metric Cards        │   polling every 15–20 s     │  • AdvancedTradingAnalytics│
│  • Trade History Table   │                             │    (FIFO lot matching)    │
│  • MoE Expert Panel      │                             │  • /api/dev/seed (demo)   │
└─────────────────────────┘                             └──────────────────────────┘
         ▲ Vite proxy /api → :8000 (dev only)
```

The backend is **stateless** — it re-reads and re-computes from
`live_gold_log.json` on every request, so no separate DB is needed.

---

## Quick Start

### Prerequisites
| Tool | Version |
|------|---------|
| Python | ≥ 3.11 |
| Node.js | ≥ 18 |
| npm | ≥ 9 |

---

### Step 1 — Backend

```bash
cd gold-dashboard/backend

# Create virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy your log and portfolio files next to main.py
cp /path/to/live_gold_log.json .
cp /path/to/portfolio.json .

# Start the server
uvicorn main:app --reload --port 8000
```

The API is now live at **http://localhost:8000**

| Endpoint | Description |
|----------|-------------|
| `GET /api/metrics` | KPIs, NAV series, portfolio state |
| `GET /api/history` | Full trade log + latest MoE analysis |
| `GET /api/health` | Health check |
| `POST /api/dev/seed` | Generate demo `live_gold_log.json` for testing |
| `GET /docs` | Auto-generated Swagger UI |

> **No log file yet?** Call `POST http://localhost:8000/api/dev/seed` once
> to generate realistic demo data. The dashboard will populate immediately.

---

### Step 2 — Frontend

```bash
cd gold-dashboard/frontend

# Install Node dependencies
npm install

# Start the dev server (proxies /api → :8000 automatically)
npm run dev
```

Open **http://localhost:5173** — the dashboard is live.

---

### Step 3 — Production Build

```bash
# Backend — run with gunicorn for production
pip install gunicorn
gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8000

# Frontend — build static files
cd frontend
npm run build           # outputs to frontend/dist/
# Serve dist/ via nginx, Caddy, or `python -m http.server`
```

---

## Environment Variables

### Backend
| Variable | Default | Description |
|----------|---------|-------------|
| `LOG_FILE` | `live_gold_log.json` | Path to the trading bot log |
| `PORTFOLIO_FILE` | `portfolio.json` | Path to portfolio state file |

```bash
LOG_FILE=/data/live_gold_log.json uvicorn main:app --reload
```

### Frontend
| Variable | Default | Description |
|----------|---------|-------------|
| `VITE_API_BASE` | `''` (proxy) | Override API base URL for production |

Create `frontend/.env.local`:
```
VITE_API_BASE=http://your-server.com
```

---

## live_gold_log.json Schema

```json
[
  {
    "date":             "2026-03-01 09:00:00",
    "action":           "BUY",
    "executed_action":  "BUY",
    "price":            4200.50,
    "amount":           "0.2857g (1200 THB)",
    "reason":           "LSTM bullish + experts aligned.",
    "nav":              1500.00,

    // Optional — populate from your MoE pipeline:
    "eco_report":       "Gold demand rising on Fed pivot. SENTIMENT SCORE: 7",
    "quant_report":     "RSI 52, EMA bullish crossover. MOMENTUM SCORE: 6",
    "currency_report":  "THB stable vs USD. CURRENCY RISK SCORE: 4",
    "lstm_signal":      "BUY",
    "lstm_prob":        "0.571"
  }
]
```

**Amount string format** (required for FIFO P/L calculation):
- BUY:  `"{grams}g ({thb} THB)"` — e.g. `"0.2857g (1200 THB)"`
- SELL: `"Sold {grams}g ({thb} THB)"` — e.g. `"Sold 0.2857g (1260 THB)"`

---

## Dashboard Features

| Section | Description |
|---------|-------------|
| **Metric Cards** | Current NAV, Win Rate, Net Profit, Sharpe Ratio — color-coded |
| **NAV Chart** | Area chart of NAV over time with ฿1500 start reference line |
| **Portfolio Bar** | Live cash / gold holdings / trade count |
| **Trade History Table** | Paginated, color-coded BUY/SELL/HOLD badges; click any row to expand MoE details |
| **MoE Expert Panel** | Latest economist, quant, and currency analyst reports with score bars |

Data auto-refreshes every **15 s** (metrics) and **20 s** (history).

---

## Connecting to Your Live Bot

In `ai_trading_firm_next.py`, the bot already writes `live_gold_log.json`.
To add MoE sub-reports to each log entry (for the expert panel), update the
`log_trade` call to include the extra keys:

```python
entry = {
    "date": ..., "action": ..., "executed_action": ...,
    "price": ..., "amount": ..., "reason": ..., "nav": ...,
    # Add these:
    "eco_report":      eco_text,
    "quant_report":    quant_text,
    "currency_report": currency_text,
    "lstm_signal":     lstm_sig,
    "lstm_prob":       lstm_prob,
}
```
