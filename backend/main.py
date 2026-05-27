"""
Gold Trading Bot — FastAPI Monitoring + Interactive Control Backend
===================================================================
New in this version:
  • Auto-starts ai_trading_firm_next.py in the background on startup
  • GET  /api/bot/pending   — returns AI decision awaiting user confirmation
  • POST /api/bot/execute   — writes user choice into pending_signal.json

Run:
    uvicorn main:app --reload --port 8000
"""

import asyncio
import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, TextIO

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from contextlib import asynccontextmanager

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
LOG_FILE = Path(os.getenv("LOG_FILE", "live_gold_log.json"))
PORTFOLIO_FILE = Path(os.getenv("PORTFOLIO_FILE", "portfolio.json"))
PENDING_FILE = Path(os.getenv("PENDING_FILE", "pending_signal.json"))
BOT_STATUS_FILE = Path(os.getenv("BOT_STATUS_FILE", "bot_status.json"))
BOT_SCRIPT = Path(os.getenv("BOT_SCRIPT", "ai_trading_firm_next.py"))
BOT_LOG_FILE = Path(os.getenv("BOT_LOG_FILE", "bot_process.log"))

STARTING_THB: float = 1500.0
RISK_FREE_RATE: float = 2.0  # percent per year (Thai savings baseline)

# Global handle for the bot subprocess
_bot_process: Optional[subprocess.Popen] = None
_bot_log_handle: Optional[TextIO] = None
_bot_monitor_task: Optional[asyncio.Task] = None


# ---------------------------------------------------------------------------
# Lifespan — start bot on server launch, terminate on shutdown
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    global _bot_process, _bot_monitor_task, _bot_log_handle

    def launch_bot():
        global _bot_process, _bot_log_handle
        if not BOT_SCRIPT.exists():
            print(
                f"[STARTUP] ⚠️  Bot script not found at {BOT_SCRIPT} — skipping auto-start."
            )
            return

        if _bot_log_handle is None or _bot_log_handle.closed:
            _bot_log_handle = open(BOT_LOG_FILE, "a", encoding="utf-8")

        print(f"[STARTUP] Launching bot: {BOT_SCRIPT}")
        _bot_process = subprocess.Popen(
            [sys.executable, str(BOT_SCRIPT)],
            stdout=_bot_log_handle,
            stderr=subprocess.STDOUT,
            text=True,
        )
        print(f"[STARTUP] Bot PID: {_bot_process.pid}")

    async def monitor_bot():
        while True:
            if _bot_process is None or _bot_process.poll() is not None:
                if BOT_SCRIPT.exists():
                    if _bot_process is not None:
                        print(
                            "[MONITOR] Bot process exited unexpectedly; restarting..."
                        )
                    launch_bot()
                else:
                    print(
                        f"[MONITOR] Bot script not found at {BOT_SCRIPT}; retrying in 10s."
                    )
            await asyncio.sleep(10)

    launch_bot()
    _bot_monitor_task = asyncio.create_task(monitor_bot())
    yield

    if _bot_monitor_task:
        _bot_monitor_task.cancel()
        try:
            await _bot_monitor_task
        except asyncio.CancelledError:
            pass

    if _bot_process and _bot_process.poll() is None:
        print("[SHUTDOWN] Terminating bot process…")
        _bot_process.terminate()
        try:
            _bot_process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            _bot_process.kill()

    if _bot_log_handle:
        try:
            _bot_log_handle.close()
        except Exception:
            pass


app = FastAPI(title="Gold Trading Bot API", version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# AdvancedTradingAnalytics — server-side telemetry engine
# ---------------------------------------------------------------------------
class AdvancedTradingAnalytics:
    @staticmethod
    def _parse_date(s: str) -> datetime:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(s, fmt)
            except ValueError:
                continue
        raise ValueError(f"Unknown date format: {s!r}")

    @staticmethod
    def _days_held(buy_date: str, sell_date: str) -> float:
        b = AdvancedTradingAnalytics._parse_date(buy_date)
        s = AdvancedTradingAnalytics._parse_date(sell_date)
        return max((s - b).total_seconds() / 86_400.0, 1.0)

    @staticmethod
    def reconstruct_trades(logs: list[dict]) -> tuple[list[dict], float, list[dict]]:
        open_lots: list[dict] = []
        closed_trades: list[dict] = []

        for entry in logs:
            act = entry.get("executed_action", entry.get("action", "HOLD")).upper()
            date_str = entry.get("date", "")
            amt_str = str(entry.get("amount", ""))

            if act == "BUY":
                try:
                    grams = float(amt_str.split("g")[0].strip())
                    thb = float(amt_str.split("(")[1].split(" ")[0].replace(",", ""))
                    open_lots.append(
                        {
                            "grams": grams,
                            "thb": thb,
                            "price_per_g": thb / grams if grams else 0,
                            "date": date_str,
                        }
                    )
                except Exception:
                    pass

            elif act == "SELL":
                try:
                    grams_sold = float(amt_str.split("Sold ")[1].split("g")[0])
                    thb_recv = float(
                        amt_str.split("(")[1].split(" ")[0].replace(",", "")
                    )
                    sell_price_g = thb_recv / grams_sold if grams_sold else 0

                    while grams_sold > 1e-9 and open_lots:
                        lot = open_lots[0]
                        if lot["grams"] <= grams_sold + 1e-9:
                            profit = lot["grams"] * sell_price_g - lot["thb"]
                            closed_trades.append(
                                {
                                    "buy_amount": lot["thb"],
                                    "sell_amount": lot["grams"] * sell_price_g,
                                    "days_held": AdvancedTradingAnalytics._days_held(
                                        lot["date"], date_str
                                    ),
                                    "profit": profit,
                                }
                            )
                            grams_sold -= lot["grams"]
                            open_lots.pop(0)
                        else:
                            partial_buy = grams_sold * lot["price_per_g"]
                            partial_sell = grams_sold * sell_price_g
                            closed_trades.append(
                                {
                                    "buy_amount": partial_buy,
                                    "sell_amount": partial_sell,
                                    "days_held": AdvancedTradingAnalytics._days_held(
                                        lot["date"], date_str
                                    ),
                                    "profit": partial_sell - partial_buy,
                                }
                            )
                            lot["grams"] -= grams_sold
                            lot["thb"] -= grams_sold * lot["price_per_g"]
                            grams_sold = 0
                except Exception:
                    pass

        last_price = 0.0
        for entry in reversed(logs):
            p = entry.get("price", 0)
            if p:
                last_price = float(p)
                break
        unrealized = sum(lot["grams"] * last_price - lot["thb"] for lot in open_lots)
        return closed_trades, unrealized, open_lots

    @staticmethod
    def generate_report(
        closed_trades: list[dict], unrealized_pl: float, nav: float
    ) -> dict:
        if not closed_trades:
            return {
                "total_trades": 0,
                "win_rate": 0.0,
                "total_profit": 0.0,
                "unrealized_pl": round(unrealized_pl, 2),
                "sharpe_ratio": 0.0,
                "avg_win": 0.0,
                "avg_loss": 0.0,
                "expectancy": 0.0,
                "nav": round(nav, 2),
                "best_annualized_trade": 0.0,
                "worst_annualized_trade": 0.0,
                "median_annualized_trade": 0.0,
                "top_10pct_annualized_trade": 0.0,
                "bottom_10pct_annualized_trade": 0.0,
                "xirr": 0.0,
                "avg_capital_per_year": STARTING_THB,
            }

        profits = [t["profit"] for t in closed_trades]
        wins = [p for p in profits if p > 0]
        losses = [p for p in profits if p <= 0]

        win_rate = (len(wins) / len(closed_trades)) * 100
        avg_win = float(np.mean(wins)) if wins else 0.0
        avg_loss = float(np.mean(losses)) if losses else 0.0
        expectancy = float(np.mean(profits))

        ann_returns = []
        for t in closed_trades:
            if t.get("buy_amount", 0) > 0 and t.get("days_held", 0) > 0:
                r = (t["profit"] / t["buy_amount"]) / t["days_held"] * 365.0 * 100.0
                ann_returns.append(r)

        sharpe = 0.0
        if len(ann_returns) > 1:
            excess = np.array(ann_returns) - RISK_FREE_RATE
            std = np.std(excess, ddof=1)
            if std > 1e-9:
                sharpe = float(np.mean(excess) / std)
        if math.isnan(sharpe) or math.isinf(sharpe):
            sharpe = 0.0

        best_ann = float(np.max(ann_returns)) if ann_returns else 0.0
        worst_ann = float(np.min(ann_returns)) if ann_returns else 0.0
        median_ann = float(np.median(ann_returns)) if ann_returns else 0.0
        top10 = float(np.percentile(ann_returns, 90)) if ann_returns else 0.0
        bottom10 = float(np.percentile(ann_returns, 10)) if ann_returns else 0.0

        return {
            "total_trades": len(closed_trades),
            "win_rate": round(win_rate, 2),
            "total_profit": round(sum(profits), 2),
            "unrealized_pl": round(unrealized_pl, 2),
            "sharpe_ratio": round(sharpe, 2),
            "avg_win": round(avg_win, 2),
            "avg_loss": round(avg_loss, 2),
            "expectancy": round(expectancy, 2),
            "nav": round(nav, 2),
            "best_annualized_trade": round(best_ann, 2),
            "worst_annualized_trade": round(worst_ann, 2),
            "median_annualized_trade": round(median_ann, 2),
            "top_10pct_annualized_trade": round(top10, 2),
            "bottom_10pct_annualized_trade": round(bottom10, 2),
            "xirr": 0.0,  # Reserved for future date-aware expansion
            "avg_capital_per_year": round(STARTING_THB, 2),
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _load_logs() -> list[dict]:
    if not LOG_FILE.exists():
        return []
    try:
        with LOG_FILE.open(encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _load_portfolio() -> dict:
    defaults = {"money": STARTING_THB, "gold_gram": 0.0, "last_price": 0.0}
    if not PORTFOLIO_FILE.exists():
        return defaults
    try:
        with PORTFOLIO_FILE.open(encoding="utf-8") as f:
            raw = json.load(f)
            # Bot uses different key names — normalise here
            normalised = {
                "money": raw.get("money", raw.get("THB_Balance", STARTING_THB)),
                "gold_gram": raw.get("gold_gram", raw.get("Gold_Gram", 0.0)),
                "last_price": raw.get("last_price", 0.0),
            }
            return {**defaults, **normalised}
    except (json.JSONDecodeError, OSError):
        return defaults


def _compute_nav(portfolio: dict, last_sell_price: float) -> float:
    return float(portfolio["money"]) + float(portfolio["gold_gram"]) * last_sell_price


def _build_nav_series(logs: list[dict]) -> list[dict]:
    series = []
    for entry in logs:
        nav = entry.get("nav")
        if nav is not None:
            series.append({"date": entry.get("date", ""), "nav": float(nav)})
    return series


def _extract_moe(entry: dict) -> dict:
    return {
        "eco": entry.get("eco_report", ""),
        "quant": entry.get("quant_report", ""),
        "currency": entry.get("currency_report", ""),
        "lstm_signal": entry.get("lstm_signal", "N/A"),
        "lstm_prob": entry.get("lstm_prob", "N/A"),
    }


# ---------------------------------------------------------------------------
# Response / Request models
# ---------------------------------------------------------------------------
class MetricsResponse(BaseModel):
    total_trades: int
    win_rate: float
    total_profit: float
    unrealized_pl: float
    sharpe_ratio: float
    avg_win: float
    avg_loss: float
    expectancy: float
    nav: float
    nav_series: list[dict]
    cash: float
    gold_gram: float
    best_annualized_trade: float
    worst_annualized_trade: float
    median_annualized_trade: float
    top_10pct_annualized_trade: float
    bottom_10pct_annualized_trade: float
    xirr: float
    avg_capital_per_year: float


class TradeEntry(BaseModel):
    date: str
    action: str
    executed_action: str
    price: float
    amount: str
    reason: str
    nav: Optional[float] = None
    eco_report: Optional[str] = None
    quant_report: Optional[str] = None
    currency_report: Optional[str] = None
    lstm_signal: Optional[str] = None
    lstm_prob: Optional[str] = None


class HistoryResponse(BaseModel):
    trades: list[TradeEntry]
    latest_moe: dict


# ── New: Bot control models ──────────────────────────────────────────
class PendingSignalResponse(BaseModel):
    has_signal: bool
    ai_action: Optional[str] = None
    ai_amount_thb: Optional[str] = None
    ai_reason: Optional[str] = None
    lstm_prob: Optional[str] = None
    lstm_signal: Optional[str] = None
    eco_report: Optional[str] = None
    quant_report: Optional[str] = None
    currency_report: Optional[str] = None
    market: Optional[dict] = None
    portfolio: Optional[dict] = None
    timestamp: Optional[str] = None


class ExecuteRequest(BaseModel):
    action: str  # "BUY" | "SELL" | "HOLD"
    timeout: bool = False


class ExecuteResponse(BaseModel):
    success: bool
    message: str
    action_written: str


class BotStatusResponse(BaseModel):
    is_alive: bool
    bot_pid: Optional[int] = None
    status: str
    next_run: Optional[float] = None
    pending_signal_exists: bool


# ---------------------------------------------------------------------------
# Existing routes
# ---------------------------------------------------------------------------
@app.get("/api/metrics", response_model=MetricsResponse)
def get_metrics():
    logs = _load_logs()
    portfolio = _load_portfolio()

    last_sell_price = float(portfolio.get("last_price", 0))
    for entry in reversed(logs):
        p = entry.get("price", 0)
        if p:
            last_sell_price = float(p)
            break

    closed_trades, unrealized_pl, _ = AdvancedTradingAnalytics.reconstruct_trades(logs)
    nav = _compute_nav(portfolio, last_sell_price)
    report = AdvancedTradingAnalytics.generate_report(closed_trades, unrealized_pl, nav)
    nav_series = _build_nav_series(logs)

    return MetricsResponse(
        **report,
        nav_series=nav_series,
        cash=round(float(portfolio["money"]), 2),
        gold_gram=round(float(portfolio["gold_gram"]), 4),
    )


@app.get("/api/history", response_model=HistoryResponse)
def get_history():
    logs = _load_logs()
    trades = []
    for entry in logs:
        try:
            price_val = (
                float(entry.get("price", 0))
                if str(entry.get("price", "MARKET")).upper() != "MARKET"
                else 0.0
            )
        except (ValueError, TypeError):
            price_val = 0.0
        trades.append(
            TradeEntry(
                date=str(entry.get("date", "")),
                action=str(entry.get("action", "HOLD")).upper(),
                executed_action=str(
                    entry.get("executed_action", entry.get("action", "HOLD"))
                ).upper(),
                price=price_val,
                amount=str(entry.get("amount", "")),
                reason=str(entry.get("reason", "")),
                nav=entry.get("nav"),
                eco_report=entry.get("eco_report"),
                quant_report=entry.get("quant_report"),
                currency_report=entry.get("currency_report"),
                lstm_signal=entry.get("lstm_signal"),
                lstm_prob=entry.get("lstm_prob"),
            )
        )

    latest_moe: dict = {}
    for entry in reversed(logs):
        moe = _extract_moe(entry)
        if any(moe.values()):
            latest_moe = {
                **moe,
                "date": entry.get("date", ""),
                "reason": entry.get("reason", ""),
            }
            break

    return HistoryResponse(trades=list(reversed(trades)), latest_moe=latest_moe)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "log_exists": LOG_FILE.exists(),
        "log_file": str(LOG_FILE),
        "bot_pid": _bot_process.pid if _bot_process else None,
        "bot_running": _bot_process is not None and _bot_process.poll() is None,
    }


# ---------------------------------------------------------------------------
# NEW: Bot control routes
# ---------------------------------------------------------------------------
@app.get("/api/bot/status", response_model=BotStatusResponse)
def bot_status():
    """Returns whether the background bot process is alive and pending signal state."""
    is_alive = _bot_process is not None and _bot_process.poll() is None
    status = "sleeping"
    next_run = None

    if PENDING_FILE.exists():
        status = "pending_user"
    elif BOT_STATUS_FILE.exists():
        try:
            with BOT_STATUS_FILE.open(encoding="utf-8") as f:
                data = json.load(f)
            status = data.get("status", "sleeping")
            next_run = data.get("next_run")
        except Exception:
            status = "sleeping"
            next_run = None

    return BotStatusResponse(
        is_alive=is_alive,
        bot_pid=_bot_process.pid if _bot_process else None,
        status=status,
        next_run=next_run,
        pending_signal_exists=PENDING_FILE.exists(),
    )


@app.get("/api/bot/pending", response_model=PendingSignalResponse)
def get_pending_signal():
    """
    Check if the bot has produced a pending AI decision that awaits user confirmation.

    Returns has_signal=True with full analysis when pending_signal.json exists
    and status == 'AWAITING_USER'.  Returns has_signal=False when the bot is
    still analyzing or no cycle is running.
    """
    if not PENDING_FILE.exists():
        return PendingSignalResponse(has_signal=False)

    try:
        with PENDING_FILE.open(encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return PendingSignalResponse(has_signal=False)

    if data.get("status") != "AWAITING_USER":
        return PendingSignalResponse(has_signal=False)

    return PendingSignalResponse(
        has_signal=True,
        ai_action=data.get("ai_action"),
        ai_amount_thb=data.get("ai_amount_thb"),
        ai_reason=data.get("ai_reason"),
        lstm_prob=data.get("lstm_prob"),
        lstm_signal=data.get("lstm_signal"),
        eco_report=data.get("eco_report"),
        quant_report=data.get("quant_report"),
        currency_report=data.get("currency_report"),
        market=data.get("market"),
        portfolio=data.get("portfolio"),
        timestamp=data.get("timestamp"),
    )


@app.post("/api/bot/execute", response_model=ExecuteResponse)
def execute_decision(req: ExecuteRequest):
    """
    Accept the user's override decision and write it into pending_signal.json
    so the background bot process can pick it up and execute the trade.
    """
    action = req.action.upper().strip()
    if action not in ("BUY", "SELL", "HOLD"):
        raise HTTPException(status_code=400, detail="action must be BUY, SELL, or HOLD")

    if not PENDING_FILE.exists():
        raise HTTPException(
            status_code=409,
            detail="No pending signal found. Bot may have already executed or is still analyzing.",
        )

    try:
        with PENDING_FILE.open(encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to read pending signal: {e}"
        )

    if data.get("status") != "AWAITING_USER":
        raise HTTPException(
            status_code=409,
            detail=f"Signal is not in AWAITING_USER state (current: {data.get('status')}).",
        )

    # Write user action — the bot polls for this
    # ถ้า timeout หมายถึง user ไม่ได้กดอะไร
    # บังคับ HOLD เท่านั้น

    if req.timeout:
        action = "HOLD"

    data["user_action"] = action
    data["user_action_at"] = datetime.now().isoformat()
    data["status"] = "USER_CONFIRMED"

    try:
        with PENDING_FILE.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to write user decision: {e}"
        )
    # =========================
    # SAVE TRADE HISTORY
    # =========================

    logs = _load_logs()

    portfolio = _load_portfolio()

    last_price = float(portfolio.get("last_price", 0))

    new_log = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        # AI แนะนำอะไร
        "action": data.get("ai_action", "HOLD"),
        # User กดอะไรจริง
        "executed_action": action,
        "price": last_price,
        "amount": "No trade" if action == "HOLD" else f"{req.action}",
        "reason": data.get("ai_reason", "Manual decision"),
        "nav": float(portfolio.get("money", 1500)),
    }

    logs.append(new_log)

    with LOG_FILE.open("w", encoding="utf-8") as f:
        json.dump(logs, f, indent=2, ensure_ascii=False)
    return ExecuteResponse(
        success=True,
        message=f"Decision '{action}' written. Bot will execute shortly.",
        action_written=action,
    )


# ---------------------------------------------------------------------------
# Dev seed — generates a realistic live_gold_log.json for testing
# ---------------------------------------------------------------------------
@app.post("/api/dev/seed")
def seed_demo_data():
    """Creates synthetic live_gold_log.json for dashboard testing."""
    import random
    from datetime import timedelta

    random.seed(42)
    base_price = 4200.0
    nav = 1500.0
    cash = 1500.0
    gold = 0.0
    entries = []
    dt = datetime(2026, 3, 1, 9, 0, 0)

    actions_seq = [
        "BUY",
        "HOLD",
        "HOLD",
        "BUY",
        "HOLD",
        "SELL",
        "HOLD",
        "BUY",
        "HOLD",
        "SELL",
        "HOLD",
        "HOLD",
        "BUY",
        "HOLD",
        "SELL",
    ]

    for act in actions_seq:
        price = base_price + random.uniform(-80, 80)
        base_price = price
        amount_str = ""
        executed = act

        if act == "BUY" and cash >= 1000:
            thb_spent = round(min(cash, 1200.0), 2)
            grams = round(thb_spent / price, 4)
            cash -= thb_spent
            gold += grams
            amount_str = f"{grams}g ({thb_spent:.0f} THB)"
        elif act == "SELL" and gold > 0:
            thb_recv = round(gold * price, 2)
            amount_str = f"Sold {gold:.4f}g ({thb_recv:.0f} THB)"
            cash += thb_recv
            gold = 0.0
        else:
            executed = "HOLD"
            amount_str = "No trade"

        nav = cash + gold * price
        entries.append(
            {
                "date": dt.strftime("%Y-%m-%d %H:%M:%S"),
                "action": act,
                "executed_action": executed,
                "price": round(price, 2),
                "amount": amount_str,
                "reason": (
                    "Bullish momentum detected."
                    if act == "BUY"
                    else "Profit target reached."
                    if act == "SELL"
                    else "Consolidation phase, monitoring."
                ),
                "nav": round(nav, 2),
                "eco_report": "Global inflation easing; gold demand moderate. SENTIMENT SCORE: 6",
                "quant_report": f"RSI at {random.randint(40, 65)}; EMA trending {'up' if random.random() > 0.5 else 'flat'}. MOMENTUM SCORE: {random.randint(5, 8)}",
                "currency_report": "THB stable vs USD. CURRENCY RISK SCORE: 4",
                "lstm_signal": act if act != "HOLD" else "HOLD",
                "lstm_prob": f"{random.uniform(0.45, 0.65):.3f}",
            }
        )
        dt += timedelta(hours=random.randint(4, 12))

    LOG_FILE.write_text(json.dumps(entries, indent=2, ensure_ascii=False))
    return {"seeded": len(entries), "file": str(LOG_FILE)}
