'use client'

import { useState } from 'react'

export interface SessionRow {
  session_id:    number
  name:          string
  params:        { robot_count: number; order_rate_per_sec: number; duration_min: number }
  status:        'RUNNING' | 'COMPLETED' | 'ABORTED'
  started_at:    string
  finished_at?:  string
  duration_sec?: number
  kpi?: {
    fulfillment_rate:         number
    mission_success_rate:     number
    avg_robot_utilization:    number
    avg_fulfillment_time_sec: number
  }
}

const STATUS_META: Record<
  string,
  { label: string; color: string; bg: string; dot: string }
> = {
  RUNNING:   { label: 'RUNNING',   color: 'text-emerald-400', bg: 'bg-emerald-950/60 border-emerald-800/60', dot: 'bg-emerald-400 animate-pulse' },
  COMPLETED: { label: 'COMPLETED', color: 'text-blue-400',    bg: 'bg-blue-950/60 border-blue-800/60',       dot: 'bg-blue-400'    },
  ABORTED:   { label: 'ABORTED',   color: 'text-red-400',     bg: 'bg-red-950/60 border-red-800/60',         dot: 'bg-red-400'     },
}

function fmtDuration(sec?: number) {
  if (!sec) return '—'
  const m = Math.floor(sec / 60)
  const s = sec % 60
  return `${m}m ${s}s`
}

function fmtDate(iso: string) {
  return new Date(iso).toLocaleString('ko-KR', {
    month:  '2-digit',
    day:    '2-digit',
    hour:   '2-digit',
    minute: '2-digit',
  })
}

export function SessionList({
  sessions,
  onViewResult,
  className,
}: {
  sessions:       SessionRow[]
  onViewResult?:  (sessionId: number) => void
  className?: string
}) {
  const [filter, setFilter] = useState<'ALL' | 'COMPLETED' | 'RUNNING'>('ALL')

  const filtered = sessions.filter(
    (s) => filter === 'ALL' || s.status === filter,
  )

  const tabs: { key: 'ALL' | 'RUNNING' | 'COMPLETED'; label: string }[] = [
    { key: 'ALL',       label: '전체'   },
    { key: 'RUNNING',   label: '실행 중' },
    { key: 'COMPLETED', label: '완료'   },
  ]

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Header + filter tabs */}
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">세션 기록</p>
        <div className="flex gap-1 bg-slate-800/60 rounded-lg p-1">
          {tabs.map(({ key, label }) => (
            <button
              key={key}
              onClick={() => setFilter(key)}
              className={`text-xs px-2.5 py-1 rounded-md font-semibold transition-colors ${
                filter === key
                  ? 'bg-slate-600 text-white shadow-sm'
                  : 'text-slate-500 hover:text-slate-300'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Session rows */}
      <div className="flex flex-col gap-2 flex-1 overflow-y-auto pr-0.5">
        {filtered.length === 0 && (
          <p className="text-slate-600 text-xs text-center py-8">세션 없음</p>
        )}
        {filtered.map((s) => {
          const meta = STATUS_META[s.status]
          return (
            <div
              key={s.session_id}
              className="bg-slate-800/60 rounded-xl px-4 py-3 flex flex-col gap-2"
            >
              {/* Row 1: ID + name + status badge */}
              <div className="flex items-center gap-2">
                <span className="text-xs text-slate-600 w-6 tabular-nums flex-shrink-0">
                  #{s.session_id}
                </span>
                <span className="text-sm font-bold text-white flex-1 truncate">{s.name}</span>
                <span
                  className={`text-xs font-bold rounded-md px-2 py-0.5 border flex items-center gap-1.5 flex-shrink-0 ${meta.bg} ${meta.color}`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full flex-shrink-0 ${meta.dot}`} />
                  {meta.label}
                </span>
              </div>

              {/* Row 2: params + date */}
              <div className="flex gap-3 text-xs text-slate-500">
                <span className="bg-slate-700/50 rounded-md px-1.5 py-0.5">
                  🤖 {s.params.robot_count}대
                </span>
                <span className="bg-slate-700/50 rounded-md px-1.5 py-0.5">
                  📦 {s.params.order_rate_per_sec}/s
                </span>
                <span className="bg-slate-700/50 rounded-md px-1.5 py-0.5">
                  ⏱ {s.params.duration_min}분
                </span>
                {s.duration_sec && (
                  <span className="bg-slate-700/50 rounded-md px-1.5 py-0.5">
                    {fmtDuration(s.duration_sec)}
                  </span>
                )}
                <span className="ml-auto text-slate-600">{fmtDate(s.started_at)}</span>
              </div>

              {/* Row 3: KPI (completed sessions only) */}
              {s.kpi && (
                <div className="flex items-center gap-3 pt-2 border-t border-white/[0.04] text-xs">
                  <span className="text-slate-500">
                    이행률{' '}
                    <span className="text-emerald-400 font-bold tabular-nums">
                      {(s.kpi.fulfillment_rate * 100).toFixed(1)}%
                    </span>
                  </span>
                  <span className="text-slate-500">
                    미션{' '}
                    <span className="text-blue-400 font-bold tabular-nums">
                      {(s.kpi.mission_success_rate * 100).toFixed(1)}%
                    </span>
                  </span>
                  <span className="text-slate-500">
                    가동{' '}
                    <span className="text-purple-400 font-bold tabular-nums">
                      {(s.kpi.avg_robot_utilization * 100).toFixed(0)}%
                    </span>
                  </span>
                  <span className="text-slate-500">
                    처리{' '}
                    <span className="text-amber-400 font-bold tabular-nums">
                      {s.kpi.avg_fulfillment_time_sec.toFixed(1)}s
                    </span>
                  </span>
                  {onViewResult && (
                    <button
                      onClick={() => onViewResult(s.session_id)}
                      className="ml-auto text-blue-400 hover:text-blue-300 transition-colors font-semibold"
                    >
                      상세 →
                    </button>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
