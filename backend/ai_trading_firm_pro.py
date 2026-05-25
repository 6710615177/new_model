import os
import time
import json
import requests
import schedule
import feedparser
import threading
import warnings
import pandas as pd
import numpy as np
import yfinance as yf
import joblib
from groq import Groq
from datetime import datetime, time as dt_time, timedelta
from tensorflow.keras.models import load_model

warnings.filterwarnings('ignore')

# =====================================================================
# 1. MASTER CONFIGURATION
# =====================================================================
GROQ_API_KEYS = [k for k in os.getenv("GROQ_KEYS", "YOUR_GROQ_API_KEY_HERE").split(",") if k.strip()]

# 🚨 UNIVERSITY API SETTINGS
ENABLE_UNIVERSITY_API = False  
TEAM_API_KEY = "YOUR_UNIVERSITY_TEAM_API_KEY_HERE"  
LOG_BASE_URL = "https://goldtrade-logs-api.poonnatuch.workers.dev"

# Portfolio Rules
STARTING_THB = 1500.00
TRADE_MIN_THB = 1000.00
PORTFOLIO_FILE = "portfolio.json"
LOG_FILE_NAME = "live_gold_log.json"
HISTORICAL_CSV = "output/prepared_gold_data.csv"
PRICE_HISTORY_FILE = "price_history.json"
BAHT_TO_GRAM = 15.244

# LSTM Config
WINDOW_SIZE = 20
BUY_THRESHOLD = 0.542
SELL_THRESHOLD = 0.456
RUN_EVERY_MINUTES = 4  
DECISION_TIMEOUT_SECONDS = 15
TRADE_QUOTAS = {
    "WD_Morning": 2, "WD_Afternoon": 2, "WD_Evening": 2,
    "WD_Late_Night": 0, "WE_Active": 2
}
NEWS_SOURCES = [("ForexFactory", "https://nfs.faireconomy.media/ff_calendar_thisweek.json")]

# =====================================================================
# 2. MOE PROMPTS
# =====================================================================
PROMPTS = {
    "system": "You are a senior quantitative commodities strategist. Respond strictly in English.",
    "eco": "Chief Economist. Analyze these recent headlines:\n{news}\nWrite a 2-sentence macroeconomic sentiment report for gold. End with SENTIMENT SCORE: (1-10).",
    "quant": "Quant Analyst. Analyze Global Gold (XAUUSD):\nGlobal Price: ${xau_price:,.2f}\nRSI: {rsi:.2f}\nEMA: {ema_signal}\n\nRecent 60-Tick History (HSH Local vs Global):\n{price_history}\n\nWrite a 2-sentence technical summary noting volatility or divergence. End with MOMENTUM SCORE: (1-10).",
    "currency": "Currency Analyst. Analyze USD/THB:\nCurrent Rate: {current_thb:.3f} THB\nTrend: {thb_trend}\nWrite a 2-sentence analysis on how this FX trend affects Thai local gold prices. End with CURRENCY RISK SCORE: (1-10).",
    "manager": """Portfolio Manager. Make the final trading decision.
Cash: {balance:,.2f} THB | Gold Held: {gold_gram:.4f} Grams.
Market: Buy @ {price_per_gram_buy:,.2f} THB/g | Sell @ {price_per_gram_sell:,.2f} THB/g.

LSTM Probability: {lstm_prob} ({lstm_signal})
--- EXPERT REPORTS ---
{eco}
{quant}
{currency}

RULES:
1. CANNOT BUY if Cash < {trade_min:,.2f} THB. CANNOT SELL if Gold is 0.
2. SPREAD PENALTY: You immediately lose ~2 THB in value for every 1000 THB invested due to dealer spreads. Only BUY if breakout is strong.
{quota_instruction}

FORMAT (3 LINES STRICTLY):
ACTION: [BUY / SELL / HOLD]
AMOUNT_THB: [Enter number e.g. 1000, 1500, or ALL]
REASONING: [1 sentence logical synthesis]"""
}

# =====================================================================
# 3. HELPERS
# =====================================================================
def ask_groq(prompt, agent_index=0):
    if not GROQ_API_KEYS: return "Expert unavailable (No API Key)"
    key = GROQ_API_KEYS[agent_index % len(GROQ_API_KEYS)]
    try:
        client = Groq(api_key=key)
        res = client.chat.completions.create(
            messages=[{"role": "system", "content": PROMPTS["system"]}, {"role": "user", "content": prompt}],
            model="llama-3.1-8b-instant", temperature=0.1, max_tokens=300
        )
        return res.choices[0].message.content.strip()
    except Exception as e:
        return f"Expert unavailable ({e})"

def get_trading_period(now):
    wd, t, d = now.weekday(), now.time(), now.date()
    if dt_time(0,0) <= t <= dt_time(1,59,59) and (d - timedelta(days=1)).weekday() < 5: return "WD_Late_Night", "Late Night", True
    if wd < 5:
        if dt_time(6,0) <= t <= dt_time(11,59,59): return "WD_Morning", "Morning", True
        elif dt_time(12,0) <= t <= dt_time(17,59,59): return "WD_Afternoon", "Afternoon", True
        elif dt_time(18,0) <= t <= dt_time(23,59,59): return "WD_Evening", "Evening", True
    elif dt_time(9,30) <= t <= dt_time(17,29,59): return "WE_Active", "Weekend Active", True
    return "CLOSED", "Out of Trading Hours", False

def update_price_history(hsh_sell, global_price):
    history = []
    if os.path.exists(PRICE_HISTORY_FILE):
        try:
            with open(PRICE_HISTORY_FILE, "r") as f: history = json.load(f)
        except: pass
    history.append({"time": datetime.now().strftime('%H:%M:%S'), "HSH_THB": hsh_sell, "Global_USD": global_price})
    history = history[-60:]
    with open(PRICE_HISTORY_FILE, "w") as f: json.dump(history, f)
    formatted = [f"[{h['time']}] HSH: {h['HSH_THB']:.0f} | Global: ${h['Global_USD']:.1f}" for h in history]
    return "\n".join(formatted[:3] + ["..."] + formatted[-3:]) if len(formatted) > 10 else "\n".join(formatted)

def get_live_market_data():
    try:
        hsh = requests.get("https://apicheckpricev3.huasengheng.com/api/Values/GetPriceSeacon", timeout=10).json()
        gold_hist = yf.Ticker("GC=F").history(period="1mo")['Close']
        thb_hist = yf.Ticker("THB=X").history(period="14d")['Close']
        
        if hsh.get('Ask965',0) == 0 or gold_hist.empty or thb_hist.empty: return None
        delta = gold_hist.diff()
        up = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
        down = -1 * delta.clip(upper=0).ewm(alpha=1/14, adjust=False).mean()
        
        return {
            'HSH_Buy': float(hsh['Bid965']), 'HSH_Sell': float(hsh['Ask965']),
            'xau_price': gold_hist.iloc[-1], 'current_thb': thb_hist.iloc[-1],
            'rsi': 100 - (100 / (1 + (up/down))).iloc[-1],
            'ema_signal': "BULLISH" if gold_hist.ewm(span=14).mean().iloc[-1] > gold_hist.ewm(span=50).mean().iloc[-1] else "BEARISH",
            'thb_trend': "WEAKENING BAHT" if thb_hist.iloc[-1] > thb_hist.iloc[0] else "STRONG BAHT",
            'ema_10': gold_hist.ewm(span=10).mean().iloc[-1], 'ema_20': gold_hist.ewm(span=20).mean().iloc[-1],
            'macd': 0, 'macd_signal': 0, 'bb_upper': gold_hist.iloc[-1]*1.02, 'bb_lower': gold_hist.iloc[-1]*0.98
        }
    except: return None

def get_lstm_prediction(live_data):
    try:
        if not os.path.exists("models/thai_gold_lstm_class.keras"): return "N/A", "HOLD (No Model)"
        model = load_model("models/thai_gold_lstm_class.keras")
        scaler = joblib.load("models/scaler.pkl")
        df = pd.read_csv(HISTORICAL_CSV, parse_dates=["datetime"], index_col="datetime").sort_index()
        features = ["Sell", "Gold_spot", "THB", "RSI", "EMA_10", "EMA_20", "MACD", "MACD_signal", "BB_upper", "BB_lower", "is_songkran", "is_newyear", "is_cny"]
        
        new_row = pd.DataFrame([{'Sell': live_data['HSH_Sell'], 'Gold_spot': live_data['xau_price'], 'THB': live_data['current_thb'], 'RSI': live_data['rsi'], 'EMA_10': live_data.get('ema_10', 0), 'EMA_20': live_data.get('ema_20', 0), 'MACD': live_data.get('macd', 0), 'MACD_signal': live_data.get('macd_signal', 0), 'BB_upper': live_data.get('bb_upper', 0), 'BB_lower': live_data.get('bb_lower', 0), 'is_songkran': 0, 'is_newyear': 0, 'is_cny': 0}], index=[pd.Timestamp.now()])
        df = pd.concat([df, new_row]).tail(WINDOW_SIZE)
        
        if len(df) < WINDOW_SIZE: return "N/A", "HOLD (Warming up)"
        prob = model.predict(np.array([scaler.transform(df[features])]), verbose=0)[0][0]
        return f"{prob:.3f}", "BUY" if prob > BUY_THRESHOLD else "SELL" if prob < SELL_THRESHOLD else "HOLD"
    except Exception as e: return "N/A", f"HOLD (LSTM Error)"

def get_news():
    try:
        ff_data = requests.get(NEWS_SOURCES[0][1], timeout=10).json()
        news = [f"[{e['currency']} Event] {e['event']}: {e.get('actual', 'TBD')}" for e in ff_data if e.get('impact') in ['High', 'Medium'] and e.get('currency', '').upper() == 'USD']
        return "\n".join(news[:5]) if news else "News feeds offline."
    except: return "News feeds offline."

# 🚨 MATCH PORTFOLIO VARIABLES WITH BACKEND
def load_save_portfolio(action, data=None):
    if action == "load":
        default = {"money": STARTING_THB, "gold_gram": 0.0, "last_price": 0.0, "Current_Date": str(datetime.now().date()), "Trades_Count": 0}
        if os.path.exists(PORTFOLIO_FILE):
            try:
                with open(PORTFOLIO_FILE, "r") as f:
                    curr = json.load(f)
                    for k,v in default.items(): 
                        if k not in curr: curr[k] = v
                    return curr
            except: pass
        return default
    elif action == "save" and data:
        with open(PORTFOLIO_FILE, "w") as f: json.dump(data, f, indent=4)

def get_input_with_timeout(prompt_text, timeout_seconds):
    print(prompt_text, end="", flush=True)
    user_input = [""]
    def input_thread():
        try: user_input[0] = input().strip().upper()
        except: pass
    thread = threading.Thread(target=input_thread); thread.daemon = True; thread.start()
    thread.join(timeout_seconds)
    if thread.is_alive(): return "TIMEOUT"
    return user_input[0]

def push_log_to_server(action, price, reason, amount, current_nav, ai_action, user_action):
    if not ENABLE_UNIVERSITY_API: return
    safe_action = action.upper() if action.upper() in ["BUY", "SELL", "HOLD"] else "HOLD"
    safe_price = "MARKET" if str(price).upper() == "MARKET" else float(price) if float(price) > 0 else "MARKET"
    payload = {"action": safe_action, "price": safe_price, "reason": reason or f"Executed {safe_action}", "signal_source": "LSTM+MoE", "executed_amount": amount, "net_asset_value": current_nav, "ai_intended_action": ai_action, "user_override_action": user_action}
    try: requests.post(f"{LOG_BASE_URL}/logs", headers={"Authorization": f"Bearer {TEAM_API_KEY}", "Content-Type": "application/json"}, json=payload, timeout=5)
    except: pass

# =====================================================================
# 4. MAIN EXECUTION FLOW
# =====================================================================
def run_firm():
    now = datetime.now()
    print(f"\n{'='*65}\nAI HYBRID ENGINE SESSION: {now.strftime('%Y-%m-%d %H:%M:%S')}\n{'='*65}")
    
    p_key, p_name, active = get_trading_period(now)
    if not active: print("[STATUS] Out of Trading Hours. Sleeping..."); return
    
    port = load_save_portfolio("load")
    if port.get('Current_Date') != str(now.date()):
        port['Current_Date'] = str(now.date()); port['Trades_Count'] = 0
        load_save_portfolio("save", port)
    
    mkt = get_live_market_data()
    if not mkt: print("[STATUS] Data unavailable. Waiting..."); return
        
    price_buy_g, price_sell_g = mkt['HSH_Sell'] / BAHT_TO_GRAM, mkt['HSH_Buy'] / BAHT_TO_GRAM
    port['last_price'] = mkt['HSH_Sell'] # Save for backend
    nav = port['money'] + (port['gold_gram'] * price_sell_g)
    history_str = update_price_history(mkt['HSH_Sell'], mkt['xau_price'])
    
    print(f"[ ASSETS ] Cash: {port['money']:,.2f} | Gold: {port['gold_gram']:.4f}g | NAV: {nav:,.2f}")
    lstm_prob, lstm_sig = get_lstm_prediction(mkt)
    print(f"[ 🧠 LSTM ENGINE ] Probability: {lstm_prob} -> Signal: {lstm_sig}")
    
    print("[ 🗣️ MoE EXPERTS ] Gathering reports...")
    eco = ask_groq(PROMPTS["eco"].format(news=get_news()), agent_index=0)
    quant = ask_groq(PROMPTS["quant"].format(price_history=history_str, **mkt), agent_index=1)
    currency = ask_groq(PROMPTS["currency"].format(**mkt), agent_index=2)
    
    quota_rule = f"QUOTA: {port['Trades_Count']} trades done. MINIMUM requirement is {TRADE_QUOTAS.get(p_key, 0)}."
    if "WE_" in p_key: quota_rule += " WEEKEND MODE: Market is illiquid. Trade minimum sizes."
    
    decision = ask_groq(PROMPTS["manager"].format(
        balance=port['money'], gold_gram=port['gold_gram'], price_per_gram_buy=price_buy_g, price_per_gram_sell=price_sell_g,
        lstm_prob=lstm_prob, lstm_signal=lstm_sig, eco=eco, quant=quant, currency=currency,
        trade_min=TRADE_MIN_THB, quota_instruction=quota_rule
    ), agent_index=3)
    
    ai_act, ai_amt, ai_reason = "HOLD", "0", "Default"
    for line in decision.split('\n'):
        if "ACTION:" in line.upper(): ai_act = line.split(":",1)[1].strip().upper()
        elif "AMOUNT_THB:" in line.upper(): ai_amt = line.split(":",1)[1].strip()
        elif "REASONING:" in line.upper(): ai_reason = line.split(":",1)[1].strip()
        
    print(f"\n[ 👔 MANAGER AGENT DECISION ]\n  * Action: {ai_act} | Amount: {ai_amt}\n  * Reason: {ai_reason}")
    
    final_act, user_log = ai_act, "AUTO"
    if ai_act == "HOLD": print("\n[UNIVERSITY RULE] ⚠️ AI Signal is HOLD. You MUST HOLD."); final_act, user_log = "HOLD", "AUTO (Forced Hold)"
    else:
        user_input = get_input_with_timeout(f">> [B/S/H] or [ENTER] to override ({DECISION_TIMEOUT_SECONDS}s): ", DECISION_TIMEOUT_SECONDS)
        if user_input in ["B", "BUY"]: final_act, user_log = "BUY", "BUY_OVERRIDE"
        elif user_input in ["S", "SELL"]: final_act, user_log = "SELL", "SELL_OVERRIDE"
        elif user_input in ["H", "HOLD"]: final_act, user_log = "HOLD", "HOLD_OVERRIDE"  
        elif user_input == "TIMEOUT": final_act, user_log = ai_act, "TIMEOUT/AUTO"

    act, exec_amt, exec_price = "HOLD", "0", mkt['HSH_Sell']
    
    if final_act == "BUY" and port['money'] >= TRADE_MIN_THB:
        target = max(TRADE_MIN_THB, min(port['money'], float(ai_amt.replace(",","")) if ai_amt.replace(",","").replace(".","").isdigit() else port['money']))
        real_buying_power = target - 2.0  # SPREAD PENALTY
        g = round(real_buying_power / price_buy_g, 4)
        port['gold_gram'] += g; port['money'] -= target
        act, exec_amt, exec_price = "BUY", f"{g}g ({target:,.2f} THB)", mkt['HSH_Sell']
        print(f"\n[EXECUTION] BUY: {exec_amt}"); port['Trades_Count'] += 1
        
    elif final_act == "SELL" and port['gold_gram'] > 0:
        g = port['gold_gram']
        cash = round(g * price_sell_g, 2)
        port['money'] += cash; port['gold_gram'] = 0.0
        act, exec_amt, exec_price = "SELL", f"Sold {g:.4f}g ({cash:,.2f} THB)", mkt['HSH_Buy']
        print(f"\n[EXECUTION] SELL: {exec_amt}"); port['Trades_Count'] += 1
    else: print("\n[EXECUTION] HOLD")
    
    load_save_portfolio("save", port)
    push_log_to_server(act, exec_price, ai_reason, exec_amt, nav, ai_act, user_log)
    
    # 🚨 BINDING TO BACKEND: Log Format
    logs = []
    if os.path.isfile(LOG_FILE_NAME):
        try:
            with open(LOG_FILE_NAME, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if content:
                    logs = json.loads(content)
        except Exception:
            logs = []
    logs.append({
        "date": now.strftime('%Y-%m-%d %H:%M:%S'), "action": ai_act, "executed_action": act, 
        "price": exec_price, "amount": exec_amt, "reason": ai_reason, "nav": nav,
        "eco_report": eco, "quant_report": quant, "currency_report": currency,
        "lstm_signal": lstm_sig, "lstm_prob": str(lstm_prob)
    })
    with open(LOG_FILE_NAME, "w", encoding="utf-8") as f: json.dump(logs, f, indent=4)

if __name__ == "__main__":
    print("[SYSTEM] Starting Bot Engine (LSTM + MoE)...")
    run_firm() 
    schedule.every(RUN_EVERY_MINUTES).minutes.do(run_firm)
    while True: schedule.run_pending(); time.sleep(1)