import React from 'react'

const VARIANTS = {
  gold:    { border: 'border-gold-500/30', glow: 'shadow-[0_0_24px_rgba(251,191,36,0.12)]', accent: 'text-gold-400' },
  green:   { border: 'border-emerald-500/30', glow: 'shadow-[0_0_24px_rgba(52,211,153,0.08)]', accent: 'text-emerald-400' },
  red:     { border: 'border-red-500/30', glow: 'shadow-[0_0_24px_rgba(248,113,113,0.08)]', accent: 'text-red-400' },
  blue:    { border: 'border-sky-500/30', glow: 'shadow-[0_0_24px_rgba(56,189,248,0.08)]', accent: 'text-sky-400' },
  neutral: { border: 'border-surface-500/60', glow: '', accent: 'text-slate-300' },
}

/**
 * @param {{ label: string, value: string|number, sub?: string, icon: React.ReactNode, variant?: keyof VARIANTS, trend?: 'up'|'down'|null }} props
 */
export default function MetricCard({ label, value, sub, icon, variant = 'neutral', trend }) {
  const v = VARIANTS[variant] ?? VARIANTS.neutral

  return (
    <div className={`
      relative overflow-hidden rounded-xl border bg-surface-800 p-5
      transition-all duration-300 hover:-translate-y-0.5
      ${v.border} ${v.glow}
      animate-slide-up
    `}>
      {/* Background accent circle */}
      <div className={`absolute -right-4 -top-4 h-20 w-20 rounded-full opacity-10 blur-2xl
        ${variant === 'gold' ? 'bg-gold-400' :
          variant === 'green' ? 'bg-emerald-400' :
          variant === 'red' ? 'bg-red-400' :
          variant === 'blue' ? 'bg-sky-400' : 'bg-slate-400'}`} />

      <div className="flex items-start justify-between">
        <div className="flex-1 min-w-0">
          <p className="font-mono text-xs tracking-widest text-slate-500 uppercase mb-2">{label}</p>
          <p className={`font-display text-2xl font-medium truncate ${v.accent}`}>
            {value ?? '—'}
          </p>
          {sub && (
            <p className="mt-1 font-mono text-xs text-slate-500 truncate">{sub}</p>
          )}
        </div>
        <div className={`ml-3 mt-0.5 flex-shrink-0 ${v.accent} opacity-80`}>
          {icon}
        </div>
      </div>

      {trend && (
        <div className={`mt-3 inline-flex items-center gap-1 font-mono text-xs px-2 py-0.5 rounded-full
          ${trend === 'up' ? 'bg-emerald-500/10 text-emerald-400' : 'bg-red-500/10 text-red-400'}`}>
          {trend === 'up' ? '▲' : '▼'} vs last session
        </div>
      )}
    </div>
  )
}
