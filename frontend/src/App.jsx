import React, { useState, useEffect, useCallback, useRef } from 'react'
import {
  TrendingUp, TrendingDown, BarChart2, Layers, Coins,
  Activity, AlertCircle, Cpu, ShieldAlert, CheckCircle2,
  Loader2, BrainCircuit, ArrowUpCircle, ArrowDownCircle,
  MinusCircle, Clock, Wifi, WifiOff,
} from 'lucide-react'

import { useMetrics, useHistory } from './hooks/useData.js'
import Header from './components/Header.jsx'
import MetricCard from './components/MetricCard.jsx'
import NAVChart from './components/NAVChart.jsx'
import TradeHistoryTable from './components/TradeHistoryTable.jsx'
import MoEPanel from './components/MoEPanel.jsx'

// ─── constants ──────────────────────────────────────────────────────────────
const API = 'http://localhost:8000'
const PENDING_POLL_MS = 4_000   // check for new AI signal every 4 s

// ─── tiny utils ─────────────────────────────────────────────────────────────
function fmt(n, prefix = '฿', decimals = 2) {
  if (n == null) return '—'
  const v = Number(n)
  const s = Math.abs(v).toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
  return `${v < 0 ? '-' : ''}${prefix}${s}`
}

function pct(n) {
  if (n == null) return '—'
  return `${Number(n).toFixed(2)}%`
}

function relativeTime(iso) {
  if (!iso) return ''
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000)
  if (diff < 60)  return `${diff}s ago`
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
  return `${Math.floor(diff / 3600)}h ago`
}


// ─── Decision Modal ──────────────────────────────────────────────────────────
/**
 * Full-screen overlay that appears when the AI bot emits a pending signal.
 * Shows AI recommendation, MoE expert summaries, portfolio snapshot,
 * and three action buttons.
 */
function DecisionModal({ signal, onDecision, submitting, submitted }) {
  const { ai_action, ai_reason, lstm_prob, lstm_signal,
          eco_report, quant_report, currency_report,
          market, portfolio, timestamp } = signal

  const actionColor = {
    BUY:  { ring: 'ring-emerald-500/40', glow: 'shadow-emerald-900/40', badge: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30' },
    SELL: { ring: 'ring-red-500/40',     glow: 'shadow-red-900/40',     badge: 'bg-red-500/20 text-red-300 border-red-500/30' },
    HOLD: { ring: 'ring-slate-500/40',   glow: 'shadow-slate-900/40',   badge: 'bg-slate-500/20 text-slate-300 border-slate-500/30' },
  }[ai_action] ?? { ring: 'ring-gold-500/40', glow: '', badge: 'bg-gold-500/20 text-gold-300 border-gold-500/30' }

  const ActionIcon = { BUY: ArrowUpCircle, SELL: ArrowDownCircle, HOLD: MinusCircle }[ai_action] ?? BrainCircuit

  return (
    /* Backdrop */
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4">
      {/* Card */}
      <div
        className={`
          relative w-full max-w-2xl max-h-[92vh] overflow-y-auto
          rounded-2xl border border-surface-600
          bg-surface-900 shadow-2xl ${actionColor.glow}
          ring-2 ${actionColor.ring}
        `}
      >
        {/* ── Header bar ── */}
        <div className="sticky top-0 z-10 flex items-center justify-between
                        border-b border-surface-700 bg-surface-900/95
                        backdrop-blur px-6 py-4">
          <div className="flex items-center gap-3">
            <span className="relative flex h-3 w-3">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-gold-400 opacity-75" />
              <span className="relative inline-flex rounded-full h-3 w-3 bg-gold-500" />
            </span>
            <span className="font-mono text-sm font-semibold text-gold-400 uppercase tracking-widest">
              Decision Required
            </span>
          </div>
          <span className="font-mono text-xs text-slate-600">
            <Clock size={11} className="inline mr-1 -mt-0.5" />
            {relativeTime(timestamp)}
          </span>
        </div>

        <div className="px-6 py-5 space-y-5">

          {/* ── AI Recommendation ── */}
          <div className="text-center space-y-2">
            <p className="font-mono text-xs text-slate-500 uppercase tracking-widest">AI Hybrid Engine Recommends</p>
            <div className="flex items-center justify-center gap-3">
              <ActionIcon size={32} className={
                ai_action === 'BUY'  ? 'text-emerald-400' :
                ai_action === 'SELL' ? 'text-red-400' : 'text-slate-400'
              } />
              <span className={`
                font-display text-4xl font-bold tracking-tight
                ${ai_action === 'BUY'  ? 'text-emerald-400' :
                  ai_action === 'SELL' ? 'text-red-400' : 'text-slate-300'}
              `}>
                {ai_action}
              </span>
            </div>
            <p className="font-mono text-xs text-slate-400 max-w-md mx-auto leading-relaxed">
              {ai_reason}
            </p>
          </div>

          {/* ── LSTM + Market snapshot ── */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { label: 'LSTM Prob',  value: lstm_prob     ?? '—' },
              { label: 'LSTM Signal', value: lstm_signal  ?? '—' },
              { label: 'Gold (XAU)', value: market?.xau_price ? `$${Number(market.xau_price).toLocaleString('en-US', { maximumFractionDigits: 0 })}` : '—' },
              { label: 'HSH Buy @',  value: market?.hsh_sell ? fmt(market.hsh_sell) : '—' },
            ].map(({ label, value }) => (
              <div key={label} className="rounded-xl border border-surface-700 bg-surface-800 p-3 text-center">
                <p className="font-mono text-[10px] text-slate-600 uppercase tracking-widest">{label}</p>
                <p className="font-mono text-sm text-slate-200 mt-0.5">{value}</p>
              </div>
            ))}
          </div>

          {/* ── Portfolio snapshot ── */}
          <div className="rounded-xl border border-surface-700 bg-surface-800 p-4">
            <p className="font-mono text-[10px] text-slate-600 uppercase tracking-widest mb-3">
              Your Portfolio Right Now
            </p>
            <div className="flex items-center justify-around gap-3">
              <div className="text-center">
                <p className="font-mono text-xs text-slate-500">Cash</p>
                <p className="font-display text-lg text-slate-200">
                  {portfolio?.thb_balance != null ? fmt(portfolio.thb_balance) : '—'}
                </p>
              </div>
              <div className="h-10 w-px bg-surface-600" />
              <div className="text-center">
                <p className="font-mono text-xs text-slate-500">Gold Held</p>
                <p className="font-display text-lg text-gold-400">
                  {portfolio?.gold_gram != null ? `${Number(portfolio.gold_gram).toFixed(4)}g` : '—'}
                </p>
              </div>
              <div className="h-10 w-px bg-surface-600" />
              <div className="text-center">
                <p className="font-mono text-xs text-slate-500">Today's Trades</p>
                <p className="font-display text-lg text-slate-200">
                  {portfolio?.trades_count ?? '—'}
                </p>
              </div>
            </div>
          </div>

          {/* ── Expert reports ── */}
          {(eco_report || quant_report || currency_report) && (
            <details className="group rounded-xl border border-surface-700 bg-surface-800">
              <summary className="cursor-pointer select-none px-4 py-3 font-mono text-xs
                                  text-slate-400 hover:text-slate-200 transition-colors
                                  list-none flex items-center justify-between">
                <span className="flex items-center gap-2">
                  <BrainCircuit size={13} />
                  MoE Expert Analysis
                </span>
                <span className="text-slate-600 text-[10px] group-open:hidden">▼ expand</span>
                <span className="text-slate-600 text-[10px] hidden group-open:block">▲ collapse</span>
              </summary>
              <div className="border-t border-surface-700 px-4 py-3 space-y-3">
                {[
                  { label: '📰 Chief Economist', text: eco_report },
                  { label: '📊 Quant Analyst',   text: quant_report },
                  { label: '💵 Currency Analyst', text: currency_report },
                ].filter(x => x.text).map(({ label, text }) => (
                  <div key={label}>
                    <p className="font-mono text-[10px] text-slate-500 uppercase mb-1">{label}</p>
                    <p className="font-mono text-xs text-slate-400 leading-relaxed">{text}</p>
                  </div>
                ))}
              </div>
            </details>
          )}

          {/* ── Action buttons ── */}
          {submitted ? (
            <div className="flex items-center justify-center gap-2 py-4 text-emerald-400">
              <CheckCircle2 size={20} />
              <span className="font-mono text-sm">Decision sent — bot is executing…</span>
            </div>
          ) : submitting ? (
            <div className="flex items-center justify-center gap-2 py-4 text-slate-400">
              <Loader2 size={20} className="animate-spin" />
              <span className="font-mono text-sm">Processing…</span>
            </div>
          ) : (
            <div className="space-y-3">
              <p className="font-mono text-xs text-slate-600 text-center uppercase tracking-widest">
                Your Override Decision
              </p>
              <div className="grid grid-cols-3 gap-3">
                {/* BUY */}
                <button
                  onClick={() => onDecision('BUY')}
                  className="
                    group flex flex-col items-center gap-1.5 rounded-xl border
                    border-emerald-500/40 bg-emerald-500/10 px-4 py-4
                    text-emerald-400 font-mono text-sm font-semibold
                    hover:bg-emerald-500/20 hover:border-emerald-500/70
                    active:scale-95 transition-all duration-150
                  "
                >
                  <ArrowUpCircle size={22} className="group-hover:scale-110 transition-transform" />
                  BUY
                </button>

                {/* SELL */}
                <button
                  onClick={() => onDecision('SELL')}
                  className="
                    group flex flex-col items-center gap-1.5 rounded-xl border
                    border-red-500/40 bg-red-500/10 px-4 py-4
                    text-red-400 font-mono text-sm font-semibold
                    hover:bg-red-500/20 hover:border-red-500/70
                    active:scale-95 transition-all duration-150
                  "
                >
                  <ArrowDownCircle size={22} className="group-hover:scale-110 transition-transform" />
                  SELL
                </button>

                {/* HOLD */}
                <button
                  onClick={() => onDecision('HOLD')}
                  className="
                    group flex flex-col items-center gap-1.5 rounded-xl border
                    border-slate-500/40 bg-slate-500/10 px-4 py-4
                    text-slate-400 font-mono text-sm font-semibold
                    hover:bg-slate-500/20 hover:border-slate-500/60
                    active:scale-95 transition-all duration-150
                  "
                >
                  <MinusCircle size={22} className="group-hover:scale-110 transition-transform" />
                  HOLD
                </button>
              </div>
              <p className="font-mono text-[10px] text-slate-700 text-center">
                Override or confirm the AI recommendation above.
                Auto-executes AI action after timeout.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}


// ─── Bot Status Banner ───────────────────────────────────────────────────────
function BotStatusBar({ hasPendingSignal, botError, botStatus, nextRun, remainingSeconds }) {
  if (botError) {
    return (
      <div className="flex items-center gap-3 rounded-xl border border-red-500/30
                      bg-red-500/10 px-5 py-3">
        <WifiOff size={14} className="text-red-400 flex-shrink-0" />
        <p className="font-mono text-xs text-red-300">
          Cannot reach backend: <span className="text-red-500">{botError}</span>
        </p>
      </div>
    )
  }

  if (hasPendingSignal || botStatus === 'pending_user') {
    return (
      <div className="flex items-center gap-3 rounded-xl border border-gold-500/40
                      bg-gold-500/10 px-5 py-3 animate-pulse">
        <ShieldAlert size={14} className="text-gold-400 flex-shrink-0" />
        <p className="font-mono text-xs text-gold-300 font-semibold">
          ⚡ AI Decision Pending — Review the modal below and confirm your action.
        </p>
      </div>
    )
  }

  if (botStatus === 'analyzing') {
    return (
      <div className="flex items-center gap-3 rounded-xl border border-surface-600/60
                      bg-surface-800/50 px-5 py-3">
        <Loader2 size={14} className="text-blue-400 animate-spin flex-shrink-0" />
        <p className="font-mono text-xs text-slate-300">
          AI is actively evaluating indicators & generating report...
        </p>
      </div>
    )
  }

  const countdownLabel = remainingSeconds != null
    ? `${String(Math.floor(remainingSeconds / 60)).padStart(2, '0')}:${String(remainingSeconds % 60).padStart(2, '0')} remaining until next AI analysis`
    : 'Waiting for next AI cycle start...'

  const nextRunLabel = nextRun != null
    ? new Date(nextRun * 1000).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : null

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-surface-600/60
                    bg-surface-800/50 px-5 py-3">
      <span className="relative flex h-2.5 w-2.5 flex-shrink-0">
        <span className="animate-ping absolute inline-flex h-full w-full
                         rounded-full bg-emerald-400 opacity-50" />
        <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500" />
      </span>
      <div className="flex items-center gap-2">
        <p className="font-mono text-xs text-slate-500">{countdownLabel}</p>
        {nextRunLabel && (
          <span className="rounded-full bg-slate-700/80 px-3 py-1 text-[10px] font-mono text-slate-300">
            Next scheduled run: {nextRunLabel}
          </span>
        )}
      </div>
      <Cpu size={12} className="text-slate-700 ml-auto" />
    </div>
  )
}


// ─── usePendingSignal hook ───────────────────────────────────────────────────
function usePendingSignal() {
  const [signal, setSignal]     = useState(null)   // null = no pending signal
  const [botError, setBotError] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [submitted, setSubmitted]   = useState(false)
  const intervalRef = useRef(null)

  const poll = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/bot/pending`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setBotError(null)

      if (data.has_signal) {
        setSignal(data)
        setSubmitted(false)   // reset submitted when a fresh signal arrives
      } else {
        setSignal(null)
      }
    } catch (err) {
      setBotError(err.message)
    }
  }, [])

  useEffect(() => {
    poll()
    intervalRef.current = setInterval(poll, PENDING_POLL_MS)
    return () => clearInterval(intervalRef.current)
  }, [poll])

  const sendDecision = useCallback(async (action) => {
    setSubmitting(true)
    try {
      const res = await fetch(`${API}/api/bot/execute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      })
      if (!res.ok) {
        const err = await res.json()
        throw new Error(err.detail ?? `HTTP ${res.status}`)
      }
      setSubmitted(true)
      // Clear signal in UI immediately; the bot will remove the file, next poll confirms
      setTimeout(() => {
        setSignal(null)
        setSubmitted(false)
      }, 3_500)
    } catch (err) {
      alert(`Failed to send decision: ${err.message}`)
    } finally {
      setSubmitting(false)
    }
  }, [])

  return { signal, botError, submitting, submitted, sendDecision }
}

function useBotStatus(pollInterval = 3000) {
  const [status, setStatus] = useState('sleeping')
  const [nextRun, setNextRun] = useState(null)
  const [remainingSeconds, setRemainingSeconds] = useState(null)
  const [botError, setBotError] = useState(null)

  useEffect(() => {
    let mounted = true
    let intervalId

    async function pollStatus() {
      try {
        const res = await fetch(`${API}/api/bot/status`)
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        const data = await res.json()
        if (!mounted) return

        setStatus(data.status ?? 'sleeping')
        setNextRun(data.next_run ?? null)
        setBotError(null)
      } catch (err) {
        if (!mounted) return
        setBotError(err.message)
      }
    }

    pollStatus()
    intervalId = setInterval(pollStatus, pollInterval)
    return () => {
      mounted = false
      clearInterval(intervalId)
    }
  }, [pollInterval])

  useEffect(() => {
    if (nextRun == null) {
      setRemainingSeconds(null)
      return
    }

    const updateRemaining = () => {
      const diff = Math.max(0, Math.round((nextRun * 1000 - Date.now()) / 1000))
      setRemainingSeconds(diff)
    }

    updateRemaining()
    const tick = setInterval(updateRemaining, 1000)
    return () => clearInterval(tick)
  }, [nextRun])

  return { status, nextRun, remainingSeconds, botError }
}


// ─── App ─────────────────────────────────────────────────────────────────────
export default function App() {
  const [activeTab, setActiveTab] = useState('history')

  const { data: metrics, loading: mLoading, error: mError,
          lastUpdated, refresh: refreshMetrics } = useMetrics(15_000)
  const { data: history, loading: hLoading, error: hError,
          refresh: refreshHistory } = useHistory(20_000)

  const { signal, botError: pendingError, submitting, submitted, sendDecision } = usePendingSignal()
  const { status: botStatus, nextRun, remainingSeconds, botError: statusError } = useBotStatus(3_000)

  const botError = pendingError || statusError
  const loading = mLoading || hLoading

  function handleRefresh() {
    refreshMetrics()
    refreshHistory()
  }

  const navSeries = metrics?.nav_series ?? []
  const navTrend  = navSeries.length >= 2
    ? (navSeries[navSeries.length - 1].nav >= navSeries[navSeries.length - 2].nav ? 'up' : 'down')
    : null

  const profitPositive = (metrics?.total_profit  ?? 0) >= 0
  const plPositive     = (metrics?.unrealized_pl ?? 0) >= 0

  return (
    <div className="min-h-screen bg-surface-950">

      {/* ── Decision Modal (full-screen overlay) ── */}
      {signal && (
        <DecisionModal
          signal={signal}
          onDecision={sendDecision}
          submitting={submitting}
          submitted={submitted}
        />
      )}

      <Header lastUpdated={lastUpdated} onRefresh={handleRefresh} loading={loading} />

      <main className="mx-auto max-w-7xl px-4 py-8 space-y-6 sm:px-6">

        {/* API error banner */}
        {(mError || hError) && (
          <div className="flex items-center gap-3 rounded-xl border border-red-500/30
                          bg-red-500/10 px-5 py-4">
            <AlertCircle size={16} className="text-red-400 flex-shrink-0" />
            <div className="font-mono text-xs text-red-300">
              <strong>API Error:</strong> {mError || hError}
              <span className="ml-3 text-red-500">— Is the FastAPI backend running on :8000?</span>
            </div>
          </div>
        )}

        {/* Bot status banner */}
        <BotStatusBar
          hasPendingSignal={!!signal}
          botError={botError}
          botStatus={botStatus}
          nextRun={nextRun}
          remainingSeconds={remainingSeconds}
        />

        {/* Portfolio status bar */}
        <div className="flex flex-wrap gap-4 items-center justify-between rounded-xl
                        border border-surface-600/60 bg-surface-800/50 px-5 py-3">
          <div className="flex items-center gap-6">
            <div>
              <p className="font-mono text-xs text-slate-600 uppercase tracking-widest">Cash</p>
              <p className="font-display text-sm text-slate-200">{fmt(metrics?.cash)}</p>
            </div>
            <div className="h-8 w-px bg-surface-600" />
            <div>
              <p className="font-mono text-xs text-slate-600 uppercase tracking-widest">Gold Held</p>
              <p className="font-display text-sm text-gold-400">
                {metrics?.gold_gram != null ? `${Number(metrics.gold_gram).toFixed(4)}g` : '—'}
              </p>
            </div>
            <div className="h-8 w-px bg-surface-600" />
            <div>
              <p className="font-mono text-xs text-slate-600 uppercase tracking-widest">Total Trades</p>
              <p className="font-display text-sm text-slate-200">{metrics?.total_trades ?? '—'}</p>
            </div>
          </div>
          <div className="flex items-center gap-2 font-mono text-xs text-slate-600">
            <Wifi size={11} className="text-emerald-600" />
            Polling every 15s · <span className="text-slate-500">Thai Gold Market (HSH)</span>
          </div>
        </div>

        {/* Metric cards */}
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <MetricCard
            label="Current NAV"
            value={fmt(metrics?.nav)}
            sub="Started ฿1,500.00"
            icon={<Coins size={20} />}
            variant="gold"
            trend={navTrend}
          />
          <MetricCard
            label="Win Rate"
            value={pct(metrics?.win_rate)}
            sub={`${metrics?.total_trades ?? 0} closed trades`}
            icon={<Activity size={20} />}
            variant={metrics?.win_rate >= 50 ? 'green' : 'red'}
          />
          <MetricCard
            label="Net Profit"
            value={fmt(metrics?.total_profit)}
            sub={`Unrealized: ${fmt(metrics?.unrealized_pl)}`}
            icon={profitPositive ? <TrendingUp size={20} /> : <TrendingDown size={20} />}
            variant={profitPositive ? 'green' : 'red'}
          />
          <MetricCard
            label="Sharpe Ratio"
            value={metrics?.sharpe_ratio != null ? Number(metrics.sharpe_ratio).toFixed(2) : '—'}
            sub="Ann. risk-adj. return"
            icon={<BarChart2 size={20} />}
            variant={metrics?.sharpe_ratio >= 1 ? 'green' : metrics?.sharpe_ratio < 0 ? 'red' : 'blue'}
          />
        </div>

        {/* NAV Chart */}
        <section className="rounded-xl border border-surface-600 bg-surface-800 p-6">
          <div className="flex items-center justify-between mb-5">
            <div>
              <h2 className="font-display text-sm font-medium text-slate-200">NAV Progress</h2>
              <p className="font-mono text-xs text-slate-600 mt-0.5">Net Asset Value over time</p>
            </div>
            <div className="font-mono text-xs text-slate-500">{navSeries.length} data points</div>
          </div>
          <NAVChart navSeries={navSeries} />
        </section>

        {/* Secondary metrics row */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="rounded-xl border border-surface-600 bg-surface-800 p-5">
            <p className="font-mono text-xs text-slate-600 uppercase tracking-widest mb-3">Avg Win / Loss</p>
            <div className="flex items-center justify-between">
              <div>
                <p className="font-mono text-xs text-emerald-400">{fmt(metrics?.avg_win)}</p>
                <p className="font-mono text-[10px] text-slate-600 mt-0.5">avg win</p>
              </div>
              <div className="h-10 w-px bg-surface-600" />
              <div className="text-right">
                <p className="font-mono text-xs text-red-400">{fmt(metrics?.avg_loss)}</p>
                <p className="font-mono text-[10px] text-slate-600 mt-0.5">avg loss</p>
              </div>
            </div>
          </div>
          <div className="rounded-xl border border-surface-600 bg-surface-800 p-5">
            <p className="font-mono text-xs text-slate-600 uppercase tracking-widest mb-3">Expectancy</p>
            <p className={`font-display text-2xl font-medium
              ${(metrics?.expectancy ?? 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
              {fmt(metrics?.expectancy)}
            </p>
            <p className="font-mono text-xs text-slate-600 mt-1">expected profit per trade</p>
          </div>
          <div className="rounded-xl border border-surface-600 bg-surface-800 p-5">
            <p className="font-mono text-xs text-slate-600 uppercase tracking-widest mb-3">Unrealized P/L</p>
            <p className={`font-display text-2xl font-medium ${plPositive ? 'text-emerald-400' : 'text-red-400'}`}>
              {fmt(metrics?.unrealized_pl)}
            </p>
            <p className="font-mono text-xs text-slate-600 mt-1">open position value</p>
          </div>
        </div>

        {/* Performance Summary */}
        <section className="rounded-xl border border-surface-600 bg-surface-800 p-6">
          <div className="flex items-center justify-between mb-5">
            <div>
              <h2 className="font-display text-sm font-medium text-slate-200">Performance Summary</h2>
              <p className="font-mono text-xs text-slate-600 mt-0.5">Detailed trade performance and statistics</p>
            </div>
            <div className="font-mono text-xs text-slate-500">Calculated from trade log</div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              { label: 'Total Closed Trades',   val: metrics?.total_trades ?? '—' },
              { label: 'Win Rate',               val: pct(metrics?.win_rate) },
              { label: 'Total Profit',           val: fmt(metrics?.total_profit) },
              { label: 'Unrealized P/L',         val: fmt(metrics?.unrealized_pl) },
              { label: 'Avg Win (THB)',           val: fmt(metrics?.avg_win) },
              { label: 'Avg Loss (THB)',          val: fmt(metrics?.avg_loss) },
              { label: 'Expectancy / Trade',      val: fmt(metrics?.expectancy) },
              { label: 'Sharpe Ratio',            val: metrics?.sharpe_ratio != null ? Number(metrics.sharpe_ratio).toFixed(2) : '—' },
            ].map(({ label, val }) => (
              <div key={label} className="rounded-xl border border-surface-600 bg-surface-900 p-4">
                <p className="font-mono text-xs text-slate-500 uppercase">{label}</p>
                <p className="font-display text-lg text-slate-200">{val}</p>
              </div>
            ))}
          </div>

          <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              { label: 'Best Annualized Trade',    val: metrics?.best_annualized_trade    != null ? `${Number(metrics.best_annualized_trade).toFixed(2)}%`    : '—' },
              { label: 'Worst Annualized Trade',   val: metrics?.worst_annualized_trade   != null ? `${Number(metrics.worst_annualized_trade).toFixed(2)}%`   : '—' },
              { label: 'Median Annualized Trade',  val: metrics?.median_annualized_trade  != null ? `${Number(metrics.median_annualized_trade).toFixed(2)}%`  : '—' },
              { label: 'Top 10% Annualized',       val: metrics?.top_10pct_annualized_trade != null ? `${Number(metrics.top_10pct_annualized_trade).toFixed(2)}%` : '—' },
              { label: 'Bottom 10% Annualized',    val: metrics?.bottom_10pct_annualized_trade != null ? `${Number(metrics.bottom_10pct_annualized_trade).toFixed(2)}%` : '—' },
              { label: 'XIRR',                     val: metrics?.xirr != null ? `${Number(metrics.xirr).toFixed(2)}%` : '—' },
              { label: 'Avg Capital / Year',        val: fmt(metrics?.avg_capital_per_year) },
              { label: '',                          val: '' },
            ].map(({ label, val }, i) => (
              <div key={i} className="rounded-xl border border-surface-600 bg-surface-900 p-4">
                <p className="font-mono text-xs text-slate-500 uppercase">{label || '\u00A0'}</p>
                <p className="font-display text-lg text-slate-200">{val || '—'}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Tabs: Trade History + MoE */}
        <section className="rounded-xl border border-surface-600 bg-surface-800">
          <div className="flex border-b border-surface-700">
            {[
              { id: 'history', label: 'Trade History',      icon: <Layers   size={13} /> },
              { id: 'moe',     label: 'MoE Expert Analysis', icon: <Activity size={13} /> },
            ].map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-2 px-5 py-4 font-mono text-xs
                  transition-colors border-b-2
                  ${activeTab === tab.id
                    ? 'border-gold-500 text-gold-400'
                    : 'border-transparent text-slate-500 hover:text-slate-300'}`}
              >
                {tab.icon}
                {tab.label}
                {tab.id === 'history' && history?.trades?.length > 0 && (
                  <span className="rounded-full bg-surface-700 px-1.5 py-0.5 text-[10px] text-slate-400">
                    {history.trades.length}
                  </span>
                )}
              </button>
            ))}
          </div>

          <div className="p-6">
            {activeTab === 'history' && <TradeHistoryTable trades={history?.trades ?? []} />}
            {activeTab === 'moe'     && <MoEPanel moe={history?.latest_moe ?? {}} />}
          </div>
        </section>

        {/* Footer */}
        <footer className="py-4 text-center font-mono text-xs text-slate-700">
          HSH Gold Bot Monitor · FastAPI + React · Interactive Decision Mode
        </footer>

      </main>
    </div>
  )
}
