import React, { useState } from 'react'

const ACTION_STYLES = {
  BUY:  { bg: 'bg-emerald-500/15', text: 'text-emerald-400', border: 'border-emerald-500/30', dot: 'bg-emerald-400' },
  SELL: { bg: 'bg-red-500/15',     text: 'text-red-400',     border: 'border-red-500/30',     dot: 'bg-red-400' },
  HOLD: { bg: 'bg-slate-500/15',   text: 'text-slate-400',   border: 'border-slate-500/30',   dot: 'bg-slate-500' },
}

function ActionBadge({ action }) {
  const s = ACTION_STYLES[action] ?? ACTION_STYLES.HOLD
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-xs font-medium ${s.bg} ${s.text} ${s.border}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} />
      {action}
    </span>
  )
}

function fmtDate(d) {
  if (!d) return '—'
  try { return new Date(d.replace(' ', 'T')).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) }
  catch { return d }
}

const PAGE_SIZE = 8

export default function TradeHistoryTable({ trades = [] }) {
  const [page, setPage] = useState(0)
  const [expanded, setExpanded] = useState(null)

  const total = Math.ceil(trades.length / PAGE_SIZE)
  const slice = trades.slice(page * PAGE_SIZE, page * PAGE_SIZE + PAGE_SIZE)

  return (
    <div>
      {/* Table */}
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-surface-600">
              {['Time', 'Action', 'Price (THB/g)', 'Amount', 'NAV', 'Reason'].map(h => (
                <th key={h} className="pb-3 pr-4 text-left font-mono text-xs text-slate-500 tracking-wider uppercase first:pl-1">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {slice.length === 0 && (
              <tr>
                <td colSpan={6} className="py-10 text-center font-mono text-sm text-slate-600">
                  No trade history available
                </td>
              </tr>
            )}
            {slice.map((trade, i) => {
              const isOpen = expanded === i
              return (
                <React.Fragment key={i}>
                  <tr
                    className="border-b border-surface-700/50 cursor-pointer transition-colors hover:bg-surface-700/30"
                    onClick={() => setExpanded(isOpen ? null : i)}
                  >
                    <td className="py-3 pr-4 pl-1 font-mono text-xs text-slate-400 whitespace-nowrap">
                      {fmtDate(trade.date)}
                    </td>
                    <td className="py-3 pr-4">
                      <ActionBadge action={trade.executed_action} />
                    </td>
                    <td className="py-3 pr-4 font-mono text-xs text-slate-300">
                      {trade.price ? `฿${Number(trade.price).toLocaleString('en-US', { minimumFractionDigits: 2 })}` : '—'}
                    </td>
                    <td className="py-3 pr-4 font-mono text-xs text-slate-300 max-w-[140px] truncate" title={trade.amount}>
                      {trade.amount || '—'}
                    </td>
                    <td className="py-3 pr-4 font-mono text-xs">
                      {trade.nav
                        ? <span className={trade.nav >= 1500 ? 'text-emerald-400' : 'text-red-400'}>
                            ฿{Number(trade.nav).toFixed(2)}
                          </span>
                        : <span className="text-slate-600">—</span>
                      }
                    </td>
                    <td className="py-3 pr-2 font-body text-xs text-slate-400 max-w-[220px]">
                      <span className="line-clamp-2">{trade.reason || '—'}</span>
                    </td>
                  </tr>
                  {isOpen && (
                    <tr className="bg-surface-700/20">
                      <td colSpan={6} className="px-4 py-3">
                        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                          {trade.eco_report && (
                            <div className="rounded-lg border border-surface-600 bg-surface-800 p-3">
                              <p className="font-mono text-xs text-gold-500 mb-1">CHIEF ECONOMIST</p>
                              <p className="font-body text-xs text-slate-300 leading-relaxed">{trade.eco_report}</p>
                            </div>
                          )}
                          {trade.quant_report && (
                            <div className="rounded-lg border border-surface-600 bg-surface-800 p-3">
                              <p className="font-mono text-xs text-sky-500 mb-1">QUANT ANALYST</p>
                              <p className="font-body text-xs text-slate-300 leading-relaxed">{trade.quant_report}</p>
                            </div>
                          )}
                          {trade.currency_report && (
                            <div className="rounded-lg border border-surface-600 bg-surface-800 p-3">
                              <p className="font-mono text-xs text-purple-400 mb-1">CURRENCY ANALYST</p>
                              <p className="font-body text-xs text-slate-300 leading-relaxed">{trade.currency_report}</p>
                            </div>
                          )}
                        </div>
                        {(trade.lstm_signal || trade.lstm_prob) && (
                          <div className="mt-2 flex items-center gap-3 font-mono text-xs text-slate-500">
                            <span>LSTM Signal: <span className="text-gold-400">{trade.lstm_signal ?? '—'}</span></span>
                            <span>Prob: <span className="text-gold-400">{trade.lstm_prob ?? '—'}</span></span>
                          </div>
                        )}
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              )
            })}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {total > 1 && (
        <div className="mt-4 flex items-center justify-between font-mono text-xs text-slate-500">
          <span>{trades.length} total trades</span>
          <div className="flex items-center gap-2">
            <button
              disabled={page === 0}
              onClick={() => setPage(p => p - 1)}
              className="rounded px-2.5 py-1 border border-surface-600 hover:border-gold-600 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
            >← prev</button>
            <span>{page + 1} / {total}</span>
            <button
              disabled={page >= total - 1}
              onClick={() => setPage(p => p + 1)}
              className="rounded px-2.5 py-1 border border-surface-600 hover:border-gold-600 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
            >next →</button>
          </div>
        </div>
      )}
    </div>
  )
}
