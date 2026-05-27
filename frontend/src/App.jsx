import React, { useState, useEffect, useCallback, useRef } from 'react'

import {
  TrendingUp,
  TrendingDown,
  BarChart2,
  Layers,
  Coins,
  Activity,
  AlertCircle,
} from 'lucide-react'

import { useMetrics, useHistory } from './hooks/useData.js'

import Header from './components/Header.jsx'
import MetricCard from './components/MetricCard.jsx'
import NAVChart from './components/NAVChart.jsx'
import TradeHistoryTable from './components/TradeHistoryTable.jsx'
import MoEPanel from './components/MoEPanel.jsx'

const API = 'http://127.0.0.1:8000'
const PENDING_POLL_MS = 3000

function fmt(n, prefix = '฿', decimals = 2) {
  if (n == null) return '—'

  const v = Number(n)

  const s = Math.abs(v).toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals
  })

  return `${v < 0 ? '-' : ''}${prefix}${s}`
}

function pct(n) {
  if (n == null) return '—'
  return `${Number(n).toFixed(2)}%`
}

function usePendingSignal() {

  const [signal, setSignal] = useState(null)
  const [botError, setBotError] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const [signalCountdown, setSignalCountdown] = useState(15)

  const intervalRef = useRef(null)

  const poll = useCallback(async () => {

    try {

      const res = await fetch(`${API}/api/bot/pending`)

      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`)
      }

      const data = await res.json()

      console.log('PENDING SIGNAL =>', data)

      setBotError(null)

      setSignal(prev => {

        // ถ้ายังเป็น signal เดิม ห้าม reset countdown
        if (
          prev &&
          data.has_signal &&
          prev.timestamp === data.timestamp
        ) {
          return prev
        }

        // signal ใหม่จริง
        if (data.has_signal) {
          setSignalCountdown(15)
          return data
        }

        return null
      })

    } catch (err) {

      console.error(err)
      setBotError(err.message)

    }

  }, [])

  useEffect(() => {

    poll()

    intervalRef.current = setInterval(
      poll,
      PENDING_POLL_MS
    )

    return () => clearInterval(intervalRef.current)

  }, [poll])

  useEffect(() => {

    if (!signal?.has_signal) return

    const timer = setInterval(() => {

      setSignalCountdown(prev => {

        if (prev <= 1) {

          clearInterval(timer)

          sendDecision('HOLD', true)

          return 0
        }

        return prev - 1

      })

    }, 1000)

    return () => clearInterval(timer)

  }, [signal?.timestamp])

  const sendDecision = useCallback(async (action, isTimeout = false) => {

    setSubmitting(true)

    try {

      const res = await fetch(`${API}/api/bot/execute`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          action,
          timeout: isTimeout
        })
      })

      const data = await res.json()

      console.log('EXECUTE RESULT =>', data)

      setSubmitted(true)

      setTimeout(() => {

        setSignal(null)
        setSubmitted(false)

      }, 3000)

    } catch (err) {

      console.error(err)
      alert(err.message)

    } finally {

      setSubmitting(false)

    }

  }, [])

  return {
    signal,
    botError,
    submitting,
    submitted,
    signalCountdown,
    sendDecision
  }
}

export default function App() {

  const [activeTab, setActiveTab] = useState('history')

  const {
    data: metrics,
    loading: mLoading,
    error: mError,
    lastUpdated,
    refresh: refreshMetrics,
  } = useMetrics(15000)

  const {
    data: history,
    loading: hLoading,
    error: hError,
    refresh: refreshHistory,
  } = useHistory(20000)

  const {
    signal,
    botError,
    submitting,
    submitted,
    signalCountdown,
    sendDecision
  } = usePendingSignal()

  const loading = mLoading || hLoading

  function handleRefresh() {
    refreshMetrics()
    refreshHistory()
  }

  const navSeries = metrics?.nav_series ?? []

  const navTrend =
    navSeries.length >= 2
      ? (
        navSeries[navSeries.length - 1].nav >=
        navSeries[navSeries.length - 2].nav
      )
        ? 'up'
        : 'down'
      : null

  const profitPositive =
    (metrics?.total_profit ?? 0) >= 0

  return (

    <div className="min-h-screen bg-surface-950">

      <Header
        lastUpdated={lastUpdated}
        onRefresh={handleRefresh}
        loading={loading}
      />

      {/* SIDE PANEL */}
      {signal && signal.has_signal && (

        <div className="fixed top-24 right-6 z-50 w-[360px]">

          <div className="rounded-2xl border border-gold-500/30 bg-surface-900/95 backdrop-blur-xl shadow-2xl overflow-hidden animate-in slide-in-from-right duration-300">

            {/* HEADER */}
            <div className="border-b border-surface-700 px-5 py-4">

              <div className="flex items-center justify-between">

                <div>

                  <p className="font-mono text-[10px] tracking-[0.25em] text-gold-400 uppercase">
                    AI Decision
                  </p>

                  <h2
                    className={`mt-2 font-display text-4xl font-bold
                    ${signal.ai_action === 'BUY'
                        ? 'text-emerald-400'
                        : signal.ai_action === 'SELL'
                          ? 'text-red-400'
                          : 'text-slate-300'
                      }`}
                  >
                    {signal.ai_action}
                  </h2>

                </div>

                <div className="text-right">

                  <p className="font-mono text-[10px] uppercase text-slate-500">
                    Auto Hold
                  </p>

                  <p className="font-display text-4xl text-white">
                    {signalCountdown}
                  </p>

                </div>

              </div>

            </div>

            {/* BODY */}
            <div className="p-5 space-y-4">

              {/* SIGNAL */}
              <div className="grid grid-cols-2 gap-3">

                <div className="rounded-xl border border-surface-700 bg-surface-800 p-3">
                  <p className="font-mono text-[10px] uppercase text-slate-500">
                    LSTM Signal
                  </p>

                  <p className="mt-2 font-display text-lg text-white">
                    {signal.lstm_signal}
                  </p>
                </div>

                <div className="rounded-xl border border-surface-700 bg-surface-800 p-3">
                  <p className="font-mono text-[10px] uppercase text-slate-500">
                    Probability
                  </p>

                  <p className="mt-2 font-display text-lg text-gold-400">
                    {signal.lstm_prob}
                  </p>
                </div>

              </div>

              {/* REASON */}
              <div className="rounded-xl border border-surface-700 bg-surface-800 p-4">

                <p className="font-mono text-[10px] uppercase text-slate-500">
                  AI Reason
                </p>

                <p className="mt-2 text-sm text-slate-300 leading-relaxed">
                  {signal.ai_reason}
                </p>

              </div>

              {/* BUTTONS */}
              <div className="grid grid-cols-3 gap-3">

                <button
                  disabled={submitting}
                  onClick={() => sendDecision('BUY')}
                  className="rounded-xl bg-emerald-500 py-4 font-mono text-sm text-black hover:bg-emerald-400 transition-all"
                >
                  BUY
                </button>

                <button
                  disabled={submitting}
                  onClick={() => sendDecision('SELL')}
                  className="rounded-xl bg-red-500 py-4 font-mono text-sm text-white hover:bg-red-400 transition-all"
                >
                  SELL
                </button>

                <button
                  disabled={submitting}
                  onClick={() => sendDecision('HOLD')}
                  className="rounded-xl bg-slate-700 py-4 font-mono text-sm text-white hover:bg-slate-600 transition-all"
                >
                  HOLD
                </button>

              </div>

              {/* STATUS */}
              {submitted && (

                <div className="rounded-xl bg-emerald-500/10 border border-emerald-500/30 p-3 text-center">

                  <p className="font-mono text-sm text-emerald-400">
                    Decision sent successfully
                  </p>

                </div>

              )}

            </div>

          </div>

        </div>

      )}

      <main className="mx-auto max-w-7xl px-4 py-8 space-y-8 sm:px-6">

        {(mError || hError || botError) && (

          <div className="flex items-center gap-3 rounded-xl border border-red-500/30 bg-red-500/10 px-5 py-4">

            <AlertCircle
              size={16}
              className="text-red-400 flex-shrink-0"
            />

            <div className="font-mono text-xs text-red-300">

              <strong>API Error:</strong>

              {' '}

              {mError || hError || botError}

            </div>

          </div>

        )}

        {/* Portfolio */}

        <div className="flex flex-wrap gap-4 items-center justify-between rounded-xl border border-surface-600/60 bg-surface-800/50 px-5 py-3">

          <div className="flex items-center gap-6">

            <div>

              <p className="font-mono text-xs text-slate-600 uppercase tracking-widest">
                Cash
              </p>

              <p className="font-display text-sm text-slate-200">
                {fmt(metrics?.cash)}
              </p>

            </div>

            <div className="h-8 w-px bg-surface-600" />

            <div>

              <p className="font-mono text-xs text-slate-600 uppercase tracking-widest">
                Gold Held
              </p>

              <p className="font-display text-sm text-gold-400">

                {metrics?.gold_gram != null
                  ? `${Number(metrics.gold_gram).toFixed(4)}g`
                  : '—'}

              </p>

            </div>

          </div>

        </div>

        {/* Metric Cards */}

        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">

          <MetricCard
            label="Current NAV"
            value={fmt(metrics?.nav)}
            sub={`Started ฿1,500.00`}
            icon={<Coins size={20} />}
            variant="gold"
            trend={navTrend}
          />

          <MetricCard
            label="Win Rate"
            value={pct(metrics?.win_rate)}
            sub={`${metrics?.total_trades ?? 0} closed trades`}
            icon={<Activity size={20} />}
            variant={
              metrics?.win_rate >= 50
                ? 'green'
                : 'red'
            }
          />

          <MetricCard
            label="Net Profit"
            value={fmt(metrics?.total_profit)}
            sub={`Unrealized: ${fmt(metrics?.unrealized_pl)}`}
            icon={
              profitPositive
                ? <TrendingUp size={20} />
                : <TrendingDown size={20} />
            }
            variant={
              profitPositive
                ? 'green'
                : 'red'
            }
          />

          <MetricCard
            label="Sharpe Ratio"
            value={
              metrics?.sharpe_ratio != null
                ? Number(metrics.sharpe_ratio).toFixed(2)
                : '—'
            }
            sub="Ann. risk-adj. return"
            icon={<BarChart2 size={20} />}
            variant="blue"
          />

        </div>

        {/* NAV Chart */}

        <section className="rounded-xl border border-surface-600 bg-surface-800 p-6">

          <div className="flex items-center justify-between mb-5">

            <div>

              <h2 className="font-display text-sm font-medium text-slate-200">
                NAV Progress
              </h2>

            </div>

          </div>

          <NAVChart navSeries={navSeries} />

        </section>

        {/* Tabs */}

        <section className="rounded-xl border border-surface-600 bg-surface-800">

          <div className="flex border-b border-surface-700">

            {[
              {
                id: 'history',
                label: 'Trade History',
                icon: <Layers size={13} />
              },
              {
                id: 'moe',
                label: 'MoE Expert Analysis',
                icon: <Activity size={13} />
              },
            ].map(tab => (

              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`flex items-center gap-2 px-5 py-4 font-mono text-xs transition-colors border-b-2
                ${activeTab === tab.id
                    ? 'border-gold-500 text-gold-400'
                    : 'border-transparent text-slate-500 hover:text-slate-300'
                  }`}
              >

                {tab.icon}

                {tab.label}

              </button>

            ))}

          </div>

          <div className="p-6">

            {activeTab === 'history' && (

              <TradeHistoryTable
                trades={history?.trades ?? []}
              />

            )}

            {activeTab === 'moe' && (

              <MoEPanel
                moe={history?.latest_moe ?? {}}
              />

            )}

          </div>

        </section>

      </main>

    </div>
  )
}