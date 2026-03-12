'use client'

export interface MissionsData {
  session_id?:          number
  total:                number
  pending:              number
  in_progress:          number
  completed:            number
  failed:               number
  aborted:              number
  success_rate:         number
  avg_duration_sec:     number
  pickup_failures:      number
  path_blocked_events:  number
  human_assist_pending: number
}

function RingGauge({
  pct,
  color,
  size = 68,
  strokeWidth = 7,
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
        x={size / 2} y={size / 2 + 4}
        textAnchor="middle" fontSize={12} fontWeight={700} fill="white"
      >
        {(pct * 100).toFixed(1)}%
      </text>
    </svg>
  )
}

export function MissionsCard({ data, className }: { data: MissionsData; className?: string }) {
  const rateColor =
    data.success_rate >= 0.97
      ? '#34D399'
      : data.success_rate >= 0.90
      ? '#FCD34D'
      : '#F87171'

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Section label */}
      <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">미션 현황</p>

      {/* Success rate ring + compact stats */}
      <div className="flex items-center gap-4">
        <RingGauge pct={data.success_rate} color={rateColor} size={68} strokeWidth={7} />
        <div className="flex flex-col gap-1.5 flex-1">
          <div className="flex justify-between items-center">
            <span className="text-xs text-slate-400">전체</span>
            <span className="text-sm font-bold text-white tabular-nums">{data.total.toLocaleString()}</span>
          </div>
          <div className="flex justify-between items-center">
            <span className="text-xs text-blue-400">진행 중</span>
            <span className="text-sm font-bold text-white tabular-nums">{data.in_progress}</span>
          </div>
          <div className="flex justify-between items-center">
            <span className="text-xs text-emerald-400">완료</span>
            <span className="text-sm font-bold text-white tabular-nums">{data.completed.toLocaleString()}</span>
          </div>
          <div className="flex justify-between items-center">
            <span className="text-xs text-red-400">실패/중단</span>
            <span className="text-sm font-bold text-white tabular-nums">{data.failed + data.aborted}</span>
          </div>
        </div>
      </div>

      {/* Human-assist critical badge */}
      {data.human_assist_pending > 0 && (
        <div className="flex items-center gap-2 bg-red-950/70 border border-red-800/60 rounded-lg px-3 py-2">
          <span className="text-red-400 text-sm font-bold leading-none">!</span>
          <span className="text-red-300 text-xs font-semibold">
            휴먼 에러 대기{' '}
            <span className="text-red-200 font-bold">{data.human_assist_pending}건</span>
          </span>
        </div>
      )}

      {/* 3 warning stat blocks */}
      <div className="grid grid-cols-3 gap-2 mt-auto">
        <div className="bg-slate-800/60 rounded-xl px-2 py-2.5 text-center">
          <p className="text-lg font-bold text-amber-400 tabular-nums">{data.pickup_failures}</p>
          <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mt-0.5">피킹 실패</p>
        </div>
        <div className="bg-slate-800/60 rounded-xl px-2 py-2.5 text-center">
          <p className="text-lg font-bold text-amber-400 tabular-nums">{data.path_blocked_events}</p>
          <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mt-0.5">경로 차단</p>
        </div>
        <div className="bg-slate-800/60 rounded-xl px-2 py-2.5 text-center">
          <p className="text-lg font-bold text-white tabular-nums">{data.avg_duration_sec.toFixed(1)}s</p>
          <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mt-0.5">평균 시간</p>
        </div>
      </div>
    </div>
  )
}
