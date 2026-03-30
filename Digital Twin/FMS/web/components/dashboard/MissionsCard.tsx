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

interface Segment { label: string; value: number; color: string }

function StackedBar({ segments }: { segments: Segment[] }) {
  const total = segments.reduce((s, x) => s + x.value, 0)
  if (total === 0) return null
  return (
    <div>
      <div className="flex h-3 rounded-full overflow-hidden gap-px">
        {segments.filter((s) => s.value > 0).map((seg) => (
          <div
            key={seg.label}
            className="h-full transition-all duration-500"
            style={{ width: `${(seg.value / total) * 100}%`, background: seg.color }}
            title={`${seg.label}: ${seg.value}`}
          />
        ))}
      </div>
      <div className="flex flex-wrap gap-x-3 gap-y-1 mt-2">
        {segments.filter((s) => s.value > 0).map((seg) => (
          <span key={seg.label} className="flex items-center gap-1 text-xs text-slate-400">
            <span className="w-2 h-2 rounded-sm flex-shrink-0" style={{ background: seg.color }} />
            {seg.label}
            <span className="text-slate-500 tabular-nums">{seg.value}</span>
          </span>
        ))}
      </div>
    </div>
  )
}

export function MissionsCard({ data, className }: { data: MissionsData; className?: string }) {
  const rateColor =
    data.success_rate >= 0.97 ? '#34D399' : data.success_rate >= 0.90 ? '#FCD34D' : '#F87171'

  const segments: Segment[] = [
    { label: '완료', value: data.completed,   color: '#34D399' },
    { label: '진행', value: data.in_progress, color: '#60A5FA' },
    { label: '대기', value: data.pending,     color: '#FCD34D' },
    { label: '실패', value: data.failed,      color: '#F87171' },
    { label: '중단', value: data.aborted,     color: '#475569' },
  ]

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Header */}
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">미션 현황</p>
        <span className="text-sm font-bold tabular-nums" style={{ color: rateColor }}>
          {(data.success_rate * 100).toFixed(1)}% 성공률
        </span>
      </div>

      {/* Stacked bar */}
      <div className="bg-slate-800/60 rounded-xl px-4 py-3">
        <div className="flex justify-between text-xs text-slate-500 mb-2.5">
          <span>미션 상태 분포</span>
          <span className="text-white font-bold tabular-nums">{data.total.toLocaleString()}건</span>
        </div>
        <StackedBar segments={segments} />
      </div>

      {/* Human assist badge */}
      {data.human_assist_pending > 0 && (
        <div className="flex items-center gap-2 bg-red-950/70 border border-red-800/60 rounded-lg px-3 py-2">
          <span className="text-red-400 text-xs font-bold w-3 text-center flex-shrink-0">!</span>
          <span className="text-red-300 text-xs font-semibold">
            휴먼 에러 대기{' '}
            <span className="text-red-200 font-bold">{data.human_assist_pending}건</span>
          </span>
        </div>
      )}

      {/* Warning stat blocks */}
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
