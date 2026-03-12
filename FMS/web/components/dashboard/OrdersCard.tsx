'use client'

export interface OrdersData {
  session_id?:              number
  total:                    number
  pending:                  number
  processing:               number
  fulfilled:                number
  cancelled:                number
  fulfillment_rate:         number
  avg_wait_time_sec:        number
  avg_fulfillment_time_sec: number
}

function Bar({ value, max, color }: { value: number; max: number; color: string }) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 0
  return (
    <div className="h-1.5 bg-slate-700/60 rounded-full overflow-hidden mt-1.5">
      <div
        className="h-full rounded-full transition-all duration-500"
        style={{ width: `${pct}%`, background: color }}
      />
    </div>
  )
}

function RingGauge({
  pct,
  color,
  size = 96,
  strokeWidth = 8,
}: {
  pct: number
  color: string
  size?: number
  strokeWidth?: number
}) {
  const r = (size - strokeWidth) / 2
  const circ = 2 * Math.PI * r
  const dash = Math.min(1, pct) * circ
  return (
    <svg width={size} height={size} style={{ display: 'block', flexShrink: 0 }}>
      <circle
        cx={size / 2} cy={size / 2} r={r}
        fill="none" stroke="#1E293B" strokeWidth={strokeWidth}
      />
      <circle
        cx={size / 2} cy={size / 2} r={r}
        fill="none" stroke={color} strokeWidth={strokeWidth}
        strokeDasharray={`${dash} ${circ}`}
        strokeLinecap="round"
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
      <text
        x={size / 2} y={size / 2 - 5}
        textAnchor="middle" fontSize={15} fontWeight={700} fill="white"
      >
        {(pct * 100).toFixed(1)}%
      </text>
      <text
        x={size / 2} y={size / 2 + 11}
        textAnchor="middle" fontSize={9} fill="#64748B"
      >
        이행률
      </text>
    </svg>
  )
}

export function OrdersCard({ data, className }: { data: OrdersData; className?: string }) {
  const rateColor =
    data.fulfillment_rate >= 0.95
      ? '#34D399'
      : data.fulfillment_rate >= 0.85
      ? '#FCD34D'
      : '#F87171'

  const rows = [
    { label: '처리 중', value: data.processing, color: '#60A5FA', bg: 'bg-blue-950/70'    },
    { label: '대기',    value: data.pending,    color: '#FCD34D', bg: 'bg-amber-950/70'   },
    { label: '완료',    value: data.fulfilled,  color: '#34D399', bg: 'bg-emerald-950/70' },
    { label: '취소',    value: data.cancelled,  color: '#F87171', bg: 'bg-red-950/70'     },
  ]

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-5${className ? ` ${className}` : ''}`}
    >
      {/* Section label */}
      <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">주문 현황</p>

      {/* Hero row: total + ring */}
      <div className="flex items-center justify-between">
        <div>
          <p className="text-5xl font-bold text-white leading-none tabular-nums">
            {data.total.toLocaleString()}
          </p>
          <p className="text-xs text-slate-500 mt-2">전체 주문</p>
        </div>
        <RingGauge pct={data.fulfillment_rate} color={rateColor} size={96} strokeWidth={8} />
      </div>

      {/* Fulfillment progress bar */}
      <div className="bg-slate-800/60 rounded-xl px-4 py-3">
        <div className="flex justify-between text-xs mb-2">
          <span className="text-slate-400">이행 진행률</span>
          <span className="font-bold" style={{ color: rateColor }}>
            {(data.fulfillment_rate * 100).toFixed(1)}%
          </span>
        </div>
        <div className="h-2 bg-slate-700/60 rounded-full overflow-hidden">
          <div
            className="h-full rounded-full transition-all duration-500"
            style={{ width: `${data.fulfillment_rate * 100}%`, background: rateColor }}
          />
        </div>
      </div>

      {/* 2×2 state grid */}
      <div className="grid grid-cols-2 gap-3 flex-1">
        {rows.map(({ label, value, color, bg }) => (
          <div key={label} className={`${bg} bg-slate-800/60 rounded-xl px-4 py-3 flex flex-col justify-between`}>
            <p className="text-2xl font-bold leading-none tabular-nums" style={{ color }}>
              {value.toLocaleString()}
            </p>
            <div>
              <p className="text-xs text-slate-400 mt-1">{label}</p>
              <Bar value={value} max={data.total} color={color} />
            </div>
          </div>
        ))}
      </div>

      {/* Time metrics */}
      <div className="bg-slate-800/60 rounded-xl px-4 py-3 flex gap-4">
        <div className="flex-1 text-center">
          <p className="text-lg font-bold text-white tabular-nums">
            {data.avg_wait_time_sec.toFixed(1)}
            <span className="text-xs font-normal text-slate-400 ml-0.5">s</span>
          </p>
          <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500 mt-0.5">평균 배정 대기</p>
        </div>
        <div className="w-px bg-white/[0.06]" />
        <div className="flex-1 text-center">
          <p className="text-lg font-bold text-white tabular-nums">
            {data.avg_fulfillment_time_sec.toFixed(1)}
            <span className="text-xs font-normal text-slate-400 ml-0.5">s</span>
          </p>
          <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500 mt-0.5">평균 처리 시간</p>
        </div>
      </div>
    </div>
  )
}
