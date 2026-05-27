import os
import time
import json
import requests
import schedule
import feedparser
import warnings
import pandas as pd
import numpy as np
import yfinance as yf
import joblib
from groq import Groq
from datetime import datetime, time as dt_time, timedelta
from tensorflow.keras.models import load_model

warnings.filterwarnings("ignore")

# =====================================================================
# 1. MASTER CONFIGURATION (HSH Rules + Uni API)
# =====================================================================
GROQ_API_KEYS = [
    k for k in os.getenv("GROQ_KEYS", "YOUR_GROQ_API_KEY_HERE").split(",") if k.strip()
]

# 🚨 UNIVERSITY API SETTINGS
ENABLE_UNIVERSITY_API = True
TEAM_API_KEY = "YOUR_UNIVERSITY_TEAM_API_KEY_HERE"
LOG_BASE_URL = "https://goldtrade-logs-api.poonnatuch.workers.dev"

# HSH ออมทอง Portfolio Rules
STARTING_THB = 1500.00
TRADE_MIN_THB = 1000.00
PORTFOLIO_FILE = "portfolio.json"
LOG_FILE_NAME = "live_gold_log.json"
HISTORICAL_CSV = "data/prepared_gold_data.csv"
BAHT_TO_GRAM = 15.244

# LSTM Config
WINDOW_SIZE = 20
BUY_THRESHOLD = 0.542
SELL_THRESHOLD = 0.456

# System & Quota Settings
RUN_EVERY_MINUTES = 15

# ── NEW: Pending-signal handshake file ──────────────────────────────
PENDING_SIGNAL_FILE = "pending_signal.json"
BOT_STATUS_FILE = "bot_status.json"
# How long (seconds) to wait for a user decision before auto-executing
# Set to 0 to wait indefinitely.
USER_DECISION_TIMEOUT = 300  # 5 minutes
# Poll interval while waiting for user decision
POLL_INTERVAL = 3  # seconds

TRADE_QUOTAS = {
    "WD_Morning": 2,
    "WD_Afternoon": 2,
    "WD_Evening": 2,
    "WD_Late_Night": 0,
    "WE_Active": 2,
}

# 📰 News Sources
NEWS_SOURCES = [
    ("ForexFactory", "https://nfs.faireconomy.media/ff_calendar_thisweek.json"),
    ("Investing.com", "https://api.investing.com/api/financials/economic-calendar"),
]

# =====================================================================
# 2. MOE (MIXTURE OF EXPERTS) PROMPT DICTIONARY
# =====================================================================
PROMPTS = {
    "system": "You are a senior quantitative commodities strategist. Respond strictly in English.",
    "eco": "Chief Economist. Analyze these recent headlines:\n{news}\nWrite a 2-sentence macroeconomic sentiment report for gold. End with SENTIMENT SCORE: (1-10).",
    "quant": "Quant Analyst. Analyze Global Gold (XAUUSD):\nGlobal Price: ${xau_price:,.2f}\nRSI: {rsi:.2f}\nEMA: {ema_signal}\nWrite a 2-sentence technical summary. End with MOMENTUM SCORE: (1-10).",
    "currency": "Currency Analyst. Analyze USD/THB:\nCurrent Rate: {current_thb:.3f} THB\nTrend: {thb_trend}\nWrite a 2-sentence analysis on how this FX trend affects Thai local gold prices. End with CURRENCY RISK SCORE: (1-10).",
    "manager": """Portfolio Manager. Make the final trading decision.
--- ASSETS ---
Cash: {balance:,.2f} THB | Gold Held: {gold_gram:.4f} Grams.
Market: Buy @ {price_per_gram_buy:,.2f} THB/g | Sell @ {price_per_gram_sell:,.2f} THB/g.

--- AI QUANT MODEL (LSTM) ---
Probability: {lstm_prob}
Mathematical Signal: {lstm_signal}

--- EXPERT REPORTS ---
{eco}
{quant}
{currency}

--- RULES ---
1. You CANNOT BUY if Cash < {trade_min:,.2f} THB. You CANNOT SELL if Gold is 0.
2. Merge the LLM Expert Sentiment with the strict LSTM Mathematical Signal.
3. If LSTM and Experts disagree, lean towards HOLD.
{quota_instruction}

FORMAT (3 LINES STRICTLY):
ACTION: [BUY / SELL / HOLD]
AMOUNT_THB: [Enter number e.g. 1000, 1500, or ALL]
REASONING: [1 sentence logical synthesis of LSTM and Experts.]""",
}


# =====================================================================
# 3. CN240 METRICS & ANALYTICS ENGINE
# =====================================================================
class AdvancedTradingAnalytics:
    @staticmethod
    def calculate_days_held(buy_date, sell_date):
        fmt = "%Y-%m-%d %H:%M:%S"
        b = datetime.strptime(buy_date, fmt) if isinstance(buy_date, str) else buy_date
        s = (
            datetime.strptime(sell_date, fmt)
            if isinstance(sell_date, str)
            else sell_date
        )
        return max((s - b).total_seconds() / 86400.0, 1.0)

    @staticmethod
    def generate_full_report(closed_trades, unrealized_pl):
        if not closed_trades:
            return {
                "Status": "No Closed Trades",
                "Unrealized P/L": f"{unrealized_pl:.2f} THB",
            }

        profits = [t["profit"] for t in closed_trades]
        wins = [p for p in profits if p > 0]
        losses = [p for p in profits if p <= 0]

        win_rate = (len(wins) / len(closed_trades)) * 100 if closed_trades else 0
        avg_win = np.mean(wins) if wins else 0
        avg_loss = np.mean(losses) if losses else 0
        expectancy = np.mean(profits) if profits else 0

        ann_returns = []
        for t in closed_trades:
            if t.get("buy_amount", 0) > 0:
                r = (t["profit"] / t["buy_amount"]) / t["days_held"] * 365.0 * 100.0
                ann_returns.append(r)

        sharpe = 0
        if len(ann_returns) > 1:
            excess = np.array(ann_returns) - 2.0
            std = np.std(excess, ddof=1)
            if std > 1e-9:
                sharpe = float(np.mean(excess) / std)

        return {
            "Total Closed Trades": len(closed_trades),
            "Win Rate": f"{win_rate:.1f}%",
            "Avg Win": f"{avg_win:.2f} THB",
            "Avg Loss": f"{avg_loss:.2f} THB",
            "Expectancy/Trade": f"{expectancy:.2f} THB",
            "Sharpe Ratio (Ann)": f"{sharpe:.3f}",
            "Unrealized P/L": f"{unrealized_pl:.2f} THB",
            "Best Ann. Trade": f"{max(ann_returns):.1f}%" if ann_returns else "N/A",
            "Worst Ann. Trade": f"{min(ann_returns):.1f}%" if ann_returns else "N/A",
        }


# =====================================================================
# 4. HELPER FUNCTIONS
# =====================================================================
_groq_key_index = 0


def get_groq_key():
    global _groq_key_index
    key = GROQ_API_KEYS[_groq_key_index % len(GROQ_API_KEYS)]
    _groq_key_index += 1
    return key


def ask_groq(prompt_text, retries=3):
    for attempt in range(retries):
        try:
            client = Groq(api_key=get_groq_key())
            response = client.chat.completions.create(
                model="llama-3.1-70b-versatile",
                messages=[
                    {"role": "system", "content": PROMPTS["system"]},
                    {"role": "user", "content": prompt_text},
                ],
                max_tokens=300,
                temperature=0.3,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"[GROQ] Error attempt {attempt + 1}: {e}")
            if attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
    return "Expert analysis unavailable."


def get_live_market_data():
    try:
        xau = yf.Ticker("GC=F")
        thb = yf.Ticker("THB=X")
        xau_hist = xau.history(period="5d", interval="1h")
        thb_hist = thb.history(period="5d", interval="1d")

        if xau_hist.empty or thb_hist.empty:
            return None

        xau_price = float(xau_hist["Close"].dropna().iloc[-1])
        thb_rate = float(thb_hist["Close"].dropna().iloc[-1])

        xau_closes = xau_hist["Close"].dropna()
        rsi = calculate_rsi(xau_closes)
        ema20 = float(xau_closes.ewm(span=20).mean().iloc[-1])
        ema50 = float(xau_closes.ewm(span=50).mean().iloc[-1])
        ema_signal = (
            "BULLISH (EMA20 > EMA50)" if ema20 > ema50 else "BEARISH (EMA20 < EMA50)"
        )

        thb_closes = thb_hist["Close"].dropna()
        thb_trend = (
            "STRENGTHENING"
            if len(thb_closes) >= 2 and thb_closes.iloc[-1] < thb_closes.iloc[-2]
            else "WEAKENING"
        )

        hsh_sell = round(xau_price / 31.1035 * thb_rate * BAHT_TO_GRAM, 2)
        hsh_buy = round(hsh_sell * 0.993, 2)

        return {
            "xau_price": xau_price,
            "current_thb": thb_rate,
            "rsi": rsi,
            "ema_signal": ema_signal,
            "thb_trend": thb_trend,
            "HSH_Sell": hsh_sell,
            "HSH_Buy": hsh_buy,
        }
    except Exception as e:
        print(f"[MARKET] Error: {e}")
        return None


def calculate_rsi(prices, period=14):
    if len(prices) < period:
        return 50.0
    delta = pd.Series(prices).diff()
    gain = delta.where(delta > 0, 0).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return float(rsi.dropna().iloc[-1]) if not rsi.dropna().empty else 50.0


def get_lstm_prediction(mkt):
    try:
        model = load_model("models/gold_model.keras")
        scaler = joblib.load("models/scaler.pkl")

        df = pd.read_csv(HISTORICAL_CSV)
        features = ["Close", "RSI", "EMA_20", "MACD", "BB_Upper", "BB_Lower"]
        data = df[features].values[-WINDOW_SIZE:]

        if len(data) < WINDOW_SIZE:
            return "N/A", "HOLD"

        scaled = scaler.transform(data)
        X = scaled.reshape(1, WINDOW_SIZE, len(features))
        prob = float(model.predict(X, verbose=0)[0][0])

        signal = (
            "BUY"
            if prob > BUY_THRESHOLD
            else "SELL"
            if prob < SELL_THRESHOLD
            else "HOLD"
        )
        return f"{prob:.3f}", signal
    except Exception as e:
        print(f"[LSTM] Model unavailable: {e}")
        return "N/A", "HOLD"


def get_news():
    news_items = []
    try:
        r = requests.get(NEWS_SOURCES[0][1], timeout=5)
        if r.ok:
            events = r.json()
            gold_keywords = [
                "gold",
                "inflation",
                "fed",
                "dollar",
                "interest rate",
                "cpi",
                "gdp",
            ]
            for item in events[:20]:
                title = item.get("title", "").lower()
                if any(kw in title for kw in gold_keywords):
                    news_items.append(f"[ForexFactory] {item.get('title')}")
    except:
        pass

    try:
        feed = feedparser.parse("https://www.bangkokpost.com/rss/data/topstories.xml")
        for e in feed.entries[:5]:
            news_items.append(f"[BKK Post] {e.get('title')}")
    except:
        pass

    return "\n".join(news_items[:5]) if news_items else "News feeds offline."


def get_trading_period(now):
    weekday = now.weekday()
    hour = now.hour

    if weekday < 5:
        if 9 <= hour < 12:
            return "WD_Morning", "Weekday Morning", True
        elif 12 <= hour < 17:
            return "WD_Afternoon", "Weekday Afternoon", True
        elif 17 <= hour < 22:
            return "WD_Evening", "Weekday Evening", True
        else:
            return "WD_Late_Night", "Weekday Late Night", False
    else:
        if 9 <= hour < 22:
            return "WE_Active", "Weekend Active", True
        else:
            return "WE_Inactive", "Weekend Inactive", False


def load_save_portfolio(action, data=None):
    if action == "load":
        default = {
            "THB_Balance": STARTING_THB,
            "Gold_Gram": 0.0,
            "Current_Date": str(datetime.now().date()),
            "Trades_Count": 0,
        }
        if os.path.exists(PORTFOLIO_FILE):
            try:
                with open(PORTFOLIO_FILE, "r") as f:
                    curr = json.load(f)
                    for k, v in default.items():
                        if k not in curr:
                            curr[k] = v
                    return curr
            except:
                pass
        return default
    elif action == "save" and data:
        with open(PORTFOLIO_FILE, "w") as f:
            json.dump(data, f, indent=4)


def parse_logs_to_metrics(current_price):
    """Parse existing log for closed-trade metrics."""
    closed, open_lots = [], []
    if not os.path.isfile(LOG_FILE_NAME):
        return [], 0.0
    try:
        with open(LOG_FILE_NAME, "r", encoding="utf-8") as f:
            logs = json.load(f)
        for entry in logs:
            act = entry.get("executed_action", entry.get("action", "HOLD")).upper()
            amt_str = str(entry.get("amount", ""))
            date_str = entry.get("date", "")
            if act == "BUY":
                try:
                    g = float(amt_str.split("g")[0].strip())
                    thb = float(amt_str.split("(")[1].split(" ")[0].replace(",", ""))
                    open_lots.append(
                        {
                            "grams": g,
                            "thb": thb,
                            "price_per_g": thb / g if g else 0,
                            "date": date_str,
                        }
                    )
                except:
                    pass
            elif act == "SELL":
                try:
                    g_sold = float(amt_str.split("Sold ")[1].split("g")[0])
                    thb_recv = float(
                        amt_str.split("(")[1].split(" ")[0].replace(",", "")
                    )
                    sell_pg = thb_recv / g_sold if g_sold else 0
                    while g_sold > 1e-9 and open_lots:
                        lot = open_lots[0]
                        if lot["grams"] <= g_sold + 1e-9:
                            profit = lot["grams"] * sell_pg - lot["thb"]
                            days = AdvancedTradingAnalytics.calculate_days_held(
                                lot["date"], date_str
                            )
                            closed.append(
                                {
                                    "buy_amount": lot["thb"],
                                    "sell_amount": lot["grams"] * sell_pg,
                                    "days_held": days,
                                    "profit": profit,
                                }
                            )
                            g_sold -= lot["grams"]
                            open_lots.pop(0)
                        else:
                            pb = g_sold * lot["price_per_g"]
                            ps = g_sold * sell_pg
                            days = AdvancedTradingAnalytics.calculate_days_held(
                                lot["date"], date_str
                            )
                            closed.append(
                                {
                                    "buy_amount": pb,
                                    "sell_amount": ps,
                                    "days_held": days,
                                    "profit": ps - pb,
                                }
                            )
                            lot["grams"] -= g_sold
                            lot["thb"] -= g_sold * lot["price_per_g"]
                            g_sold = 0
                except:
                    pass
        unrealized = sum(lot["grams"] * current_price - lot["thb"] for lot in open_lots)
        return closed, unrealized
    except:
        return [], 0.0


def push_log_to_server(
    action, price, reason, amount, current_nav, ai_action, user_action
):
    if not ENABLE_UNIVERSITY_API:
        return

    valid_actions = ["BUY", "SELL", "HOLD"]
    safe_action = action.upper() if action.upper() in valid_actions else "HOLD"
    try:
        safe_price = float(price) if str(price).upper() != "MARKET" else "MARKET"
    except:
        safe_price = "MARKET"

    payload = {
        "action": safe_action,
        "price": safe_price,
        "reason": reason.strip()
        if reason
        else f"Executed {safe_action} based on AI evaluation.",
        "signal_source": "LSTM+MoE_Hybrid",
        "executed_amount": amount,
        "net_asset_value": current_nav,
        "ai_intended_action": ai_action,
        "user_override_action": user_action,
    }
    try:
        headers = {
            "Authorization": f"Bearer {TEAM_API_KEY}",
            "Content-Type": "application/json",
        }
        res = requests.post(
            f"{LOG_BASE_URL}/logs", headers=headers, json=payload, timeout=5
        )
        if res.status_code == 201:
            print(
                f"[API SYNC] ✅ Success (Log ID: {res.json().get('data', {}).get('id', 'N/A')})"
            )
        else:
            print(f"[API SYNC] ❌ Failed: HTTP {res.status_code}")
    except Exception as e:
        print(f"[API SYNC] ⚠️ Connection Error: {e}")


# =====================================================================
# 5. PENDING SIGNAL HANDSHAKE  ←  NEW
#    Replace terminal input() with a file-based signal mechanism.
# =====================================================================


def write_pending_signal(
    ai_act: str,
    ai_amt: str,
    ai_reason: str,
    eco: str,
    quant: str,
    currency: str,
    lstm_prob: str,
    lstm_sig: str,
    mkt: dict,
    port: dict,
):
    """
    Write the AI analysis result to pending_signal.json.
    Status 'AWAITING_USER' means the frontend should display the Decision Modal.
    """
    payload = {
        "status": "AWAITING_USER",
        "timestamp": datetime.now().isoformat(),
        "ai_action": ai_act,
        "ai_amount_thb": ai_amt,
        "ai_reason": ai_reason,
        "lstm_prob": lstm_prob,
        "lstm_signal": lstm_sig,
        "eco_report": eco,
        "quant_report": quant,
        "currency_report": currency,
        "market": {
            "xau_price": mkt.get("xau_price"),
            "hsh_sell": mkt.get("HSH_Sell"),
            "hsh_buy": mkt.get("HSH_Buy"),
            "thb_rate": mkt.get("current_thb"),
            "rsi": mkt.get("rsi"),
            "ema_signal": mkt.get("ema_signal"),
        },
        "portfolio": {
            "thb_balance": port.get("THB_Balance"),
            "gold_gram": port.get("Gold_Gram"),
            "trades_count": port.get("Trades_Count"),
        },
        "user_action": None,  # Will be filled by the backend /execute endpoint
    }
    with open(PENDING_SIGNAL_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(f"[PENDING] ✅ Signal written → {PENDING_SIGNAL_FILE}  (AI: {ai_act})")


def wait_for_user_decision(ai_act: str) -> tuple[str, str]:
    """
    Poll pending_signal.json until the user has set 'user_action'.

    If timeout expires and user does NOT choose anything:
    -> FORCE HOLD
    """

    if ai_act == "HOLD":
        print("[PENDING] AI decided HOLD — auto-executing without user input.")
        _clear_pending_signal()
        return "HOLD", "AUTO_HOLD"

    print(
        f"[PENDING] Waiting for user decision... "
        f"(timeout={USER_DECISION_TIMEOUT}s, poll={POLL_INTERVAL}s)"
    )

    deadline = (
        time.time() + USER_DECISION_TIMEOUT
        if USER_DECISION_TIMEOUT > 0
        else float("inf")
    )

    while time.time() < deadline:
        try:
            if os.path.exists(PENDING_SIGNAL_FILE):
                with open(PENDING_SIGNAL_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)

                user_action = data.get("user_action")

                if user_action and user_action.upper() in ("BUY", "SELL", "HOLD"):
                    chosen = user_action.upper()

                    label = f"USER_{chosen}"

                    print(f"[PENDING] ✅ User chose: {chosen}")

                    _clear_pending_signal()

                    return chosen, label

        except Exception as e:
            print(f"[PENDING] Read error: {e}")

        time.sleep(POLL_INTERVAL)

    # IMPORTANT:
    # ถ้า timeout และ user ไม่กดอะไร
    # ห้าม execute BUY/SELL เด็ดขาด
    print("[PENDING] ⏱ Timeout reached. FORCING HOLD.")

    _clear_pending_signal()

    return "HOLD", "TIMEOUT_HOLD"


def _clear_pending_signal():
    """Remove the pending signal file after decision is consumed."""
    try:
        if os.path.exists(PENDING_SIGNAL_FILE):
            os.remove(PENDING_SIGNAL_FILE)
            print(f"[PENDING] 🗑  {PENDING_SIGNAL_FILE} cleared.")
    except Exception as e:
        print(f"[PENDING] Clear error: {e}")


def write_bot_status(
    status: str, last_run: float, next_run=None, cycle_minutes: int = RUN_EVERY_MINUTES
):
    payload = {
        "status": status,
        "last_run": float(last_run),
        "next_run": float(next_run) if next_run is not None else None,
        "cycle_minutes": cycle_minutes,
    }
    try:
        with open(BOT_STATUS_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
    except Exception as e:
        print(f"[BOT STATUS] Failed to write {BOT_STATUS_FILE}: {e}")


# =====================================================================
# 6. MAIN EXECUTION FLOW (MoE + LSTM)
# =====================================================================
def run_firm():
    now = datetime.now()
    print(
        f"\n{'=' * 65}\nAI HYBRID ENGINE SESSION: {now.strftime('%Y-%m-%d %H:%M:%S')}\n{'=' * 65}"
    )
    write_bot_status("analyzing", time.time(), None)

    p_key, p_name, active = get_trading_period(now)
    if not active:
        print("[STATUS] Out of Trading Hours. Sleeping...")
        next_run_ts = time.time() + (RUN_EVERY_MINUTES * 60)
        write_bot_status("sleeping", time.time(), next_run_ts)
        return

    port = load_save_portfolio("load")
    if port.get("Current_Date") != str(now.date()):
        port["Current_Date"] = str(now.date())
        port["Trades_Count"] = 0
        load_save_portfolio("save", port)

    mkt = get_live_market_data()
    if not mkt:
        print("[STATUS] Data unavailable. Waiting...")
        next_run_ts = time.time() + (RUN_EVERY_MINUTES * 60)
        write_bot_status("sleeping", time.time(), next_run_ts)
        return

    price_buy_g = mkt["HSH_Sell"] / BAHT_TO_GRAM
    price_sell_g = mkt["HSH_Buy"] / BAHT_TO_GRAM
    nav = port["THB_Balance"] + (port["Gold_Gram"] * price_sell_g)

    # 1. Print CN240 Metrics
    closed, unrealized = parse_logs_to_metrics(price_sell_g)
    report = AdvancedTradingAnalytics.generate_full_report(closed, unrealized)
    print("\n[ CN240 MT5 METRICS ]")
    for k, v in report.items():
        print(f"  * {k:<28}: {v:>12}")

    print(
        f"\n[ ASSETS ] Cash: {port['THB_Balance']:,.2f} | Gold: {port['Gold_Gram']:.4f}g | NAV: {nav:,.2f}"
    )

    # 2. Get LSTM Prediction
    lstm_prob, lstm_sig = get_lstm_prediction(mkt)
    print(f"\n[ 🧠 LSTM ENGINE ] Probability: {lstm_prob} -> Signal: {lstm_sig}")

    # 3. Get LLM Mixture of Experts
    print("[ 🗣️ MoE EXPERTS ] Gathering reports...")
    eco = ask_groq(PROMPTS["eco"].format(news=get_news()))
    quant = ask_groq(PROMPTS["quant"].format(**mkt))
    currency = ask_groq(PROMPTS["currency"].format(**mkt))

    print(f"  * Eco: {eco.split('.')[-1].strip()}")
    print(f"  * Quant: {quant.split('.')[-1].strip()}")
    print(f"  * FX: {currency.split('.')[-1].strip()}")

    # 4. Manager Agent Decision
    target_trades = TRADE_QUOTAS.get(p_key, 0)
    current_trades = port["Trades_Count"]
    quota_rule = (
        f"QUOTA: You have done {current_trades} trades. "
        f"The MINIMUM requirement is {target_trades}. "
        "You CAN trade more if there is a good opportunity."
    )
    if "WE_" in p_key:
        quota_rule += " WEEKEND MODE: Market is illiquid. Trade minimum sizes."

    decision = ask_groq(
        PROMPTS["manager"].format(
            balance=port["THB_Balance"],
            gold_gram=port["Gold_Gram"],
            price_per_gram_buy=price_buy_g,
            price_per_gram_sell=price_sell_g,
            lstm_prob=lstm_prob,
            lstm_signal=lstm_sig,
            eco=eco,
            quant=quant,
            currency=currency,
            trade_min=TRADE_MIN_THB,
            quota_instruction=quota_rule,
        )
    )

    ai_act, ai_amt, ai_reason = "HOLD", "0", "Default"
    for line in decision.split("\n"):
        if "ACTION:" in line.upper():
            ai_act = line.split(":", 1)[1].strip().upper()
        elif "AMOUNT_THB:" in line.upper():
            ai_amt = line.split(":", 1)[1].strip()
        elif "REASONING:" in line.upper():
            ai_reason = line.split(":", 1)[1].strip()

    print(
        f"\n[ 👔 MANAGER AGENT DECISION ]\n  * Action: {ai_act} | Amount: {ai_amt}\n  * Reason: {ai_reason}"
    )
    print(f"  * Minimum Quota Progress: {current_trades}/{target_trades}")

    # ── NEW: Write pending signal and wait for user decision ──────────
    write_pending_signal(
        ai_act, ai_amt, ai_reason, eco, quant, currency, lstm_prob, lstm_sig, mkt, port
    )

    final_act, user_log = wait_for_user_decision(ai_act)
    # ─────────────────────────────────────────────────────────────────

    # 5. Execution (HSH Rules)
    act, exec_amt, exec_price = "HOLD", "0", mkt["HSH_Sell"]

    if final_act == "BUY" and port["THB_Balance"] >= TRADE_MIN_THB:
        try:
            target = float(ai_amt.replace(",", ""))
        except ValueError:
            target = port["THB_Balance"]
        target = min(port["THB_Balance"], max(TRADE_MIN_THB, target))
        g = round(target / price_buy_g, 4)
        port["Gold_Gram"] += g
        port["THB_Balance"] -= target
        act = "BUY"
        exec_amt = f"{g}g ({target:,.2f} THB)"
        exec_price = mkt["HSH_Sell"]
        print(f"\n[EXECUTION] BUY: {exec_amt}")
        port["Trades_Count"] += 1

    elif final_act == "SELL" and port["Gold_Gram"] > 0:
        g = port["Gold_Gram"]
        cash = round(g * price_sell_g, 2)
        port["THB_Balance"] += cash
        port["Gold_Gram"] = 0.0
        act = "SELL"
        exec_amt = f"Sold {g:.4f}g ({cash:,.2f} THB)"
        exec_price = mkt["HSH_Buy"]
        print(f"\n[EXECUTION] SELL: {exec_amt}")
        port["Trades_Count"] += 1

    else:
        act = "HOLD"
        exec_price = "MARKET"
        print("\n[EXECUTION] HOLD")

    load_save_portfolio("save", port)

    # 6. Logging & API Sync
    push_log_to_server(act, exec_price, ai_reason, exec_amt, nav, ai_act, user_log)

    logs = []
    if os.path.isfile(LOG_FILE_NAME):
        with open(LOG_FILE_NAME, "r", encoding="utf-8") as f:
            logs = json.load(f)
    logs.append(
        {
            "date": now.strftime("%Y-%m-%d %H:%M:%S"),
            "action": ai_act,
            "executed_action": act,
            "price": exec_price,
            "amount": exec_amt,
            "reason": ai_reason,
            "nav": nav,
            "eco_report": eco,
            "quant_report": quant,
            "currency_report": currency,
            "lstm_signal": lstm_sig,
            "lstm_prob": lstm_prob,
        }
    )
    with open(LOG_FILE_NAME, "w", encoding="utf-8") as f:
        json.dump(logs, f, indent=4, ensure_ascii=False)

    next_run_ts = time.time() + (RUN_EVERY_MINUTES * 60)
    write_bot_status("sleeping", time.time(), next_run_ts)
    print(f"\n[DONE] Cycle complete. Next run in {RUN_EVERY_MINUTES} minutes.")


# =====================================================================
# 7. ENTRY POINT
# =====================================================================
if __name__ == "__main__":
    print("[SYSTEM] Starting Hybrid AI Firm (LSTM + MoE) — Web-Controlled Mode")
    print(f"[SYSTEM] Pending signal file: {PENDING_SIGNAL_FILE}")
    print(f"[SYSTEM] User decision timeout: {USER_DECISION_TIMEOUT}s")

    # Ensure no stale pending signal from a previous crash
    _clear_pending_signal()

    run_firm()
    schedule.every(RUN_EVERY_MINUTES).minutes.do(run_firm)
    print(f"\n[SYSTEM] Scheduler active. Running every {RUN_EVERY_MINUTES} minutes...")
    while True:
        schedule.run_pending()
        time.sleep(1)
