'use client'

export interface CartSummary {
  total:       number
  idle:        number
  moving:      number
  working:     number
  charging:    number
  error:       number
  avg_battery: number
}

export interface CartItem {
  cart_id:            number
  state:              string
  battery_level:      number
  current_mission_id: string | null
  missions_completed: number
}

export interface CartsData {
  summary: CartSummary
  carts:   CartItem[]
}

const STATE_META: Record<string, { label: string; color: string; dot: string; text: string }> = {
  CART_STATE_IDLE:     { label: '대기', color: '#60A5FA', dot: 'bg-blue-400',    text: 'text-blue-400'    },
  CART_STATE_MOVING:   { label: '이동', color: '#34D399', dot: 'bg-emerald-400', text: 'text-emerald-400' },
  CART_STATE_AVOIDING: { label: '회피', color: '#FCD34D', dot: 'bg-amber-400',   text: 'text-amber-400'   },
  CART_STATE_WORKING:  { label: '작업', color: '#C084FC', dot: 'bg-purple-400',  text: 'text-purple-400'  },
  CART_STATE_CHARGING: { label: '충전', color: '#22D3EE', dot: 'bg-cyan-400',    text: 'text-cyan-400'    },
  CART_STATE_ERROR:    { label: '오류', color: '#F87171', dot: 'bg-red-400',     text: 'text-red-400'     },
}

interface DonutSegment { label: string; value: number; color: string }

function DonutChart({
  segments,
  size = 96,
  strokeWidth = 16,
}: {
  segments: DonutSegment[]
  size?: number
  strokeWidth?: number
}) {
  const total = segments.reduce((s, x) => s + x.value, 0)
  const r = (size - strokeWidth) / 2
  const circ = 2 * Math.PI * r
  let cumulativePct = 0

  return (
    <svg width={size} height={size} style={{ flexShrink: 0 }}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#1E293B" strokeWidth={strokeWidth} />
      {total > 0 &&
        segments
          .filter((s) => s.value > 0)
          .map((seg, i) => {
            const pct = seg.value / total
            const arc = pct * circ
            const startDeg = -90 + cumulativePct * 360
            cumulativePct += pct
            return (
              <circle
                key={i}
                cx={size / 2}
                cy={size / 2}
                r={r}
                fill="none"
                stroke={seg.color}
                strokeWidth={strokeWidth}
                strokeDasharray={`${arc} ${circ}`}
                transform={`rotate(${startDeg} ${size / 2} ${size / 2})`}
              />
            )
          })}
      <text
        x={size / 2} y={size / 2 - 5}
        textAnchor="middle" fontSize={18} fontWeight={700} fill="white"
      >
        {total}
      </text>
      <text
        x={size / 2} y={size / 2 + 11}
        textAnchor="middle" fontSize={9} fill="#64748B"
      >
        TOTAL
      </text>
    </svg>
  )
}

function BatteryBar({ pct, compact = false }: { pct: number; compact?: boolean }) {
  const color = pct > 50 ? '#34D399' : pct > 20 ? '#FCD34D' : '#F87171'
  return (
    <div className="flex items-center gap-1.5">
      <div className={`flex-1 ${compact ? 'h-1' : 'h-1.5'} bg-slate-700/60 rounded-full overflow-hidden`}>
        <div
          className="h-full rounded-full transition-all duration-500"
          style={{ width: `${Math.min(100, pct)}%`, background: color }}
        />
      </div>
      <span className="text-xs w-9 text-right tabular-nums" style={{ color }}>
        {pct.toFixed(0)}%
      </span>
    </div>
  )
}

export function CartFleetCard({ data, className }: { data: CartsData; className?: string }) {
  const s = data.summary

  const donutSegments: DonutSegment[] = [
    { label: '대기', value: s.idle,     color: '#60A5FA' },
    { label: '이동', value: s.moving,   color: '#34D399' },
    { label: '작업', value: s.working,  color: '#C084FC' },
    { label: '충전', value: s.charging, color: '#22D3EE' },
    { label: '오류', value: s.error,    color: '#F87171' },
  ]

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Header */}
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">로봇 현황</p>
        <span className="text-xs text-slate-500 bg-slate-800/60 rounded-md px-2 py-0.5 font-semibold">
          Fleet {s.total}대
        </span>
      </div>

      <div className="flex gap-4 flex-1 min-h-0">
        {/* Left: donut + legend + avg battery */}
        <div className="flex flex-col items-center gap-3 w-40 flex-shrink-0">
          <DonutChart segments={donutSegments} size={96} strokeWidth={16} />

          {/* Legend */}
          <div className="w-full flex flex-col gap-1">
            {donutSegments.filter((s) => s.value > 0).map((seg) => (
              <div key={seg.label} className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 text-slate-400">
                  <span className="w-2 h-2 rounded-sm flex-shrink-0" style={{ background: seg.color }} />
                  {seg.label}
                </span>
                <span className="font-bold tabular-nums" style={{ color: seg.color }}>{seg.value}</span>
              </div>
            ))}
          </div>

          {/* Avg battery */}
          <div className="bg-slate-800/60 rounded-xl px-3 py-2 w-full mt-auto">
            <div className="flex justify-between text-xs mb-1.5">
              <span className="text-[11px] text-slate-500">평균 배터리</span>
              <span className="text-white font-bold tabular-nums">{s.avg_battery.toFixed(1)}%</span>
            </div>
            <BatteryBar pct={s.avg_battery} />
          </div>
        </div>

        {/* Right: scrollable cart list */}
        <div className="flex-1 flex flex-col gap-1.5 overflow-y-auto min-h-0 pr-0.5">
          {data.carts.map((cart) => {
            const meta = STATE_META[cart.state] ?? {
              label: cart.state, color: '#94A3B8', dot: 'bg-slate-400', text: 'text-slate-400',
            }
            return (
              <div
                key={cart.cart_id}
                className="flex items-center gap-2 bg-slate-800/60 rounded-xl px-3 py-2 flex-shrink-0"
              >
                <div className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${meta.dot}`} />
                <span className="text-xs text-slate-400 w-14 flex-shrink-0 font-mono">
                  Cart #{cart.cart_id}
                </span>
                <span className={`text-xs font-semibold flex-shrink-0 w-9 ${meta.text}`}>
                  {meta.label}
                </span>
                <div className="flex-1 min-w-0">
                  {cart.current_mission_id ? (
                    <span className="text-xs text-slate-500 truncate block font-mono">
                      {cart.current_mission_id}
                    </span>
                  ) : (
                    <span className="text-xs text-slate-700">—</span>
                  )}
                </div>
                <div className="w-24 flex-shrink-0">
                  <BatteryBar pct={cart.battery_level} compact />
                </div>
                <span className="text-xs text-slate-600 flex-shrink-0 w-8 text-right tabular-nums">
                  {cart.missions_completed}건
                </span>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
