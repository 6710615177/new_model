import React, { useMemo } from 'react'
import {
  ResponsiveContainer, AreaChart, Area,
  XAxis, YAxis, Tooltip, CartesianGrid, ReferenceLine,
} from 'recharts'

const STARTING_NAV = 1500

function fmt(v) {
  if (v == null) return '—'
  return `฿${Number(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

function shortDate(dateStr) {
  if (!dateStr) return ''
  try {
    const d = new Date(dateStr.replace(' ', 'T'))
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
  } catch {
    return dateStr.slice(5, 10)
  }
}

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null
  const nav = payload[0]?.value
  const delta = nav - STARTING_NAV
  return (
    <div className="rounded-lg border border-surface-500 bg-surface-800 px-4 py-3 font-mono text-xs shadow-xl">
      <p className="text-slate-400 mb-1">{label}</p>
      <p className="text-gold-400 text-sm font-medium">{fmt(nav)}</p>
      <p className={delta >= 0 ? 'text-emerald-400' : 'text-red-400'}>
        {delta >= 0 ? '+' : ''}{fmt(delta)} vs start
      </p>
    </div>
  )
}

export default function NAVChart({ navSeries = [] }) {
  const data = useMemo(() => {
    if (!navSeries.length) return []
    return navSeries.map((pt) => ({
      date: shortDate(pt.date),
      fullDate: pt.date,
      nav: pt.nav,
    }))
  }, [navSeries])

  const minNav = useMemo(() => Math.min(...data.map(d => d.nav), STARTING_NAV) * 0.997, [data])
  const maxNav = useMemo(() => Math.max(...data.map(d => d.nav), STARTING_NAV) * 1.003, [data])
  const latest = data[data.length - 1]?.nav
  const isUp = latest >= STARTING_NAV

  if (!data.length) {
    return (
      <div className="flex items-center justify-center h-48 text-slate-600 font-mono text-sm">
        No NAV data yet
      </div>
    )
  }

  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={data} margin={{ top: 8, right: 16, left: 8, bottom: 0 }}>
        <defs>
          <linearGradient id="navGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={isUp ? '#34d399' : '#f87171'} stopOpacity={0.3} />
            <stop offset="95%" stopColor={isUp ? '#34d399' : '#f87171'} stopOpacity={0} />
          </linearGradient>
        </defs>

        <CartesianGrid strokeDasharray="3 4" stroke="rgba(255,255,255,0.04)" vertical={false} />

        <XAxis
          dataKey="date"
          tick={{ fill: '#64748b', fontSize: 11, fontFamily: 'DM Mono, monospace' }}
          axisLine={false}
          tickLine={false}
          interval="preserveStartEnd"
        />
        <YAxis
          domain={[minNav, maxNav]}
          tick={{ fill: '#64748b', fontSize: 11, fontFamily: 'DM Mono, monospace' }}
          axisLine={false}
          tickLine={false}
          tickFormatter={(v) => `฿${v.toFixed(0)}`}
          width={62}
        />
        <Tooltip content={<CustomTooltip />} />

        <ReferenceLine
          y={STARTING_NAV}
          stroke="rgba(251,191,36,0.25)"
          strokeDasharray="4 4"
          label={{ value: 'Start ฿1500', fill: '#92400e', fontSize: 10, fontFamily: 'DM Mono, monospace', position: 'insideTopRight' }}
        />

        <Area
          type="monotoneX"
          dataKey="nav"
          stroke={isUp ? '#34d399' : '#f87171'}
          strokeWidth={2}
          fill="url(#navGrad)"
          dot={false}
          activeDot={{ r: 4, fill: isUp ? '#34d399' : '#f87171', strokeWidth: 0 }}
        />
      </AreaChart>
    </ResponsiveContainer>
  )
}
