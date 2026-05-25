import React from 'react'
import { RefreshCw, Activity } from 'lucide-react'

export default function Header({ lastUpdated, onRefresh, loading }) {
  const timeStr = lastUpdated
    ? lastUpdated.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : null

  return (
    <header className="sticky top-0 z-20 border-b border-surface-700 bg-surface-950/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
        {/* Logo */}
        <div className="flex items-center gap-3">
          <div className="relative flex h-8 w-8 items-center justify-center rounded-lg bg-gold-500/10 border border-gold-500/30">
            <span className="text-base">⊛</span>
          </div>
          <div>
            <h1 className="font-display text-sm font-medium text-gold-400 tracking-wider">
              HSH GOLD BOT
            </h1>
            <p className="font-mono text-[10px] text-slate-600 tracking-widest uppercase">Monitor v1.0</p>
          </div>
        </div>

        {/* Status pill */}
        <div className="hidden sm:flex items-center gap-2 rounded-full border border-emerald-500/20 bg-emerald-500/5 px-3 py-1.5">
          <span className="relative flex h-2 w-2">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
            <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
          </span>
          <span className="font-mono text-xs text-emerald-400">LIVE</span>
        </div>

        {/* Right controls */}
        <div className="flex items-center gap-4">
          {timeStr && (
            <div className="hidden md:block text-right">
              <p className="font-mono text-xs text-slate-600">Last updated</p>
              <p className="font-mono text-xs text-slate-400">{timeStr}</p>
            </div>
          )}
          <button
            onClick={onRefresh}
            disabled={loading}
            className="flex items-center gap-2 rounded-lg border border-surface-600 bg-surface-800 px-3 py-2 font-mono text-xs text-slate-400
              hover:border-gold-600 hover:text-gold-400 disabled:opacity-50 disabled:cursor-wait transition-all"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </div>
    </header>
  )
}
