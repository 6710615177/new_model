import React from 'react'

function extractScore(text, label) {
  if (!text) return null
  const m = text.match(new RegExp(`${label}[:\\s]+([0-9]+(?:\\.[0-9]+)?)`, 'i'))
  return m ? Number(m[1]) : null
}

function ScoreBar({ score, max = 10 }) {
  if (score == null) return null
  const pct = Math.min(100, (score / max) * 100)
  const color = score >= 7 ? '#34d399' : score >= 4 ? '#fbbf24' : '#f87171'
  return (
    <div className="mt-2 flex items-center gap-2">
      <div className="flex-1 h-1.5 rounded-full bg-surface-600 overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{ width: `${pct}%`, backgroundColor: color }}
        />
      </div>
      <span className="font-mono text-xs" style={{ color }}>{score}/10</span>
    </div>
  )
}

const EXPERTS = [
  {
    key: 'eco',
    title: 'Chief Economist',
    scoreLabel: 'SENTIMENT SCORE',
    accent: 'border-gold-600/30 bg-gold-500/5',
    tag: 'text-gold-400',
    icon: '📊',
  },
  {
    key: 'quant',
    title: 'Quant Analyst',
    scoreLabel: 'MOMENTUM SCORE',
    accent: 'border-sky-600/30 bg-sky-500/5',
    tag: 'text-sky-400',
    icon: '📈',
  },
  {
    key: 'currency',
    title: 'Currency Analyst',
    scoreLabel: 'CURRENCY RISK SCORE',
    accent: 'border-purple-600/30 bg-purple-500/5',
    tag: 'text-purple-400',
    icon: '💱',
  },
]

function fmtDate(d) {
  if (!d) return null
  try { return new Date(d.replace(' ', 'T')).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' }) }
  catch { return d }
}

export default function MoEPanel({ moe = {} }) {
  const hasData = EXPERTS.some(e => moe[e.key])

  if (!hasData) {
    return (
      <div className="flex items-center justify-center h-32 text-slate-600 font-mono text-sm">
        No expert analysis in log yet
      </div>
    )
  }

  return (
    <div>
      {/* Header meta */}
      <div className="mb-4 flex items-center justify-between">
        <div>
          {moe.date && (
            <p className="font-mono text-xs text-slate-500">Last analysis: {fmtDate(moe.date)}</p>
          )}
        </div>
        {(moe.lstm_signal || moe.lstm_prob) && (
          <div className="flex items-center gap-3 font-mono text-xs">
            <span className="text-slate-500">LSTM</span>
            <span className={`px-2 py-0.5 rounded-full border text-xs
              ${moe.lstm_signal === 'BUY'  ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-400' :
                moe.lstm_signal === 'SELL' ? 'bg-red-500/15 border-red-500/30 text-red-400' :
                                              'bg-slate-500/15 border-slate-500/30 text-slate-400'}`}>
              {moe.lstm_signal ?? 'N/A'}
            </span>
            {moe.lstm_prob && <span className="text-slate-400">p={moe.lstm_prob}</span>}
          </div>
        )}
      </div>

      {/* Expert cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {EXPERTS.map(({ key, title, scoreLabel, accent, tag, icon }) => {
          const text = moe[key]
          if (!text) return null
          const score = extractScore(text, scoreLabel)
          // Strip the score line from body text
          const body = text.replace(new RegExp(`${scoreLabel}[:\\s]+[0-9]+(?:\\.[0-9]+)?`, 'gi'), '').trim()

          return (
            <div key={key} className={`rounded-xl border p-4 ${accent}`}>
              <div className={`flex items-center gap-2 mb-3 ${tag}`}>
                <span className="text-base">{icon}</span>
                <span className="font-mono text-xs font-medium tracking-wider uppercase">{title}</span>
              </div>
              <p className="font-body text-xs text-slate-300 leading-relaxed">{body || '—'}</p>
              <ScoreBar score={score} />
              {score != null && (
                <p className="mt-1 font-mono text-xs text-slate-600">
                  {scoreLabel.replace(/_/g, ' ').toLowerCase()}
                </p>
              )}
            </div>
          )
        })}
      </div>

      {/* Final reasoning */}
      {moe.reason && (
        <div className="mt-4 rounded-xl border border-surface-500/60 bg-surface-700/30 px-4 py-3">
          <p className="font-mono text-xs text-gold-500 mb-1.5">PORTFOLIO MANAGER · FINAL REASONING</p>
          <p className="font-body text-sm text-slate-300 leading-relaxed">{moe.reason}</p>
        </div>
      )}
    </div>
  )
}
