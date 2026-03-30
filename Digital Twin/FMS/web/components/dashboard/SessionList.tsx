'use client'

import { useState, useCallback } from 'react'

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

interface OrderStats {
  total: number
  fulfilled: number
  cancelled: number
  avg_fulfillment_secs: number | null
}

interface MissionStats {
  total: number
  completed: number
  failed: number
  avg_duration_secs: number | null
}

interface SessionDetail {
  session_id: number
  name: string
  description: string | null
  params: Record<string, unknown>
  result_summary: Record<string, unknown> | null
  status: string
  started_at: string
  finished_at: string | null
  orders: OrderStats
  missions: MissionStats
  total_events: number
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

function fmtDateFull(iso: string) {
  return new Date(iso).toLocaleString('ko-KR', {
    year:   'numeric',
    month:  '2-digit',
    day:    '2-digit',
    hour:   '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

function pct(n: number, d: number) {
  if (d === 0) return '—'
  return ((n / d) * 100).toFixed(1) + '%'
}

/* ─── Stat card inside detail panel ─── */
function StatCard({ label, value, sub, color }: { label: string; value: string; sub?: string; color: string }) {
  return (
    <div className="bg-slate-900/80 rounded-lg p-3 flex flex-col gap-1">
      <span className="text-[10px] uppercase tracking-wider text-slate-500 font-semibold">{label}</span>
      <span className={`text-lg font-bold tabular-nums ${color}`}>{value}</span>
      {sub && <span className="text-[10px] text-slate-600">{sub}</span>}
    </div>
  )
}

/* ─── Expandable detail panel ─── */
function SessionDetailPanel({ detail }: { detail: SessionDetail }) {
  const { orders: o, missions: m } = detail
  const pendingOrders = o.total - o.fulfilled - o.cancelled

  return (
    <div className="pt-3 mt-1 border-t border-white/[0.06] flex flex-col gap-3 animate-in slide-in-from-top-2 duration-200">
      {/* Description */}
      {detail.description && (
        <p className="text-xs text-slate-400 italic">{detail.description}</p>
      )}

      {/* Time info */}
      <div className="flex gap-4 text-[11px] text-slate-500">
        <span>시작: <span className="text-slate-300">{fmtDateFull(detail.started_at)}</span></span>
        {detail.finished_at && (
          <span>종료: <span className="text-slate-300">{fmtDateFull(detail.finished_at)}</span></span>
        )}
      </div>

      {/* Orders section */}
      <div>
        <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mb-2">주문 (Orders)</p>
        <div className="grid grid-cols-4 gap-2">
          <StatCard label="전체" value={String(o.total)} color="text-white" />
          <StatCard
            label="이행"
            value={String(o.fulfilled)}
            sub={pct(o.fulfilled, o.total)}
            color="text-emerald-400"
          />
          <StatCard
            label="취소"
            value={String(o.cancelled)}
            sub={pct(o.cancelled, o.total)}
            color="text-red-400"
          />
          <StatCard
            label="대기"
            value={String(pendingOrders)}
            sub={pct(pendingOrders, o.total)}
            color="text-amber-400"
          />
        </div>
        {o.avg_fulfillment_secs != null && (
          <div className="mt-2 text-xs text-slate-500">
            평균 이행 시간: <span className="text-amber-400 font-bold tabular-nums">{o.avg_fulfillment_secs.toFixed(1)}s</span>
          </div>
        )}
      </div>

      {/* Missions section */}
      <div>
        <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mb-2">미션 (Missions)</p>
        <div className="grid grid-cols-4 gap-2">
          <StatCard label="전체" value={String(m.total)} color="text-white" />
          <StatCard
            label="완료"
            value={String(m.completed)}
            sub={pct(m.completed, m.total)}
            color="text-blue-400"
          />
          <StatCard
            label="실패"
            value={String(m.failed)}
            sub={pct(m.failed, m.total)}
            color="text-red-400"
          />
          <StatCard
            label="기타"
            value={String(m.total - m.completed - m.failed)}
            sub={pct(m.total - m.completed - m.failed, m.total)}
            color="text-slate-400"
          />
        </div>
        {m.avg_duration_secs != null && (
          <div className="mt-2 text-xs text-slate-500">
            평균 미션 소요: <span className="text-blue-400 font-bold tabular-nums">{m.avg_duration_secs.toFixed(1)}s</span>
          </div>
        )}
      </div>

      {/* Events + result_summary */}
      <div className="flex items-center gap-4 text-xs text-slate-500">
        <span>총 이벤트: <span className="text-white font-bold tabular-nums">{detail.total_events.toLocaleString()}</span></span>
      </div>

      {detail.result_summary && Object.keys(detail.result_summary).length > 0 && (
        <div>
          <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mb-1">결과 요약 (Result Summary)</p>
          <pre className="text-[10px] text-slate-400 bg-slate-900/80 rounded-lg p-2 overflow-x-auto whitespace-pre-wrap">
            {JSON.stringify(detail.result_summary, null, 2)}
          </pre>
        </div>
      )}
    </div>
  )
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
  const [expandedId, setExpandedId] = useState<number | null>(null)
  const [details, setDetails] = useState<Record<number, SessionDetail>>({})
  const [loading, setLoading] = useState<number | null>(null)

  const apiBase = process.env.NEXT_PUBLIC_FMS_API_URL || 'http://localhost:8080'

  /** KPI 목 데이터로 fallback 상세 생성 */
  const buildFallback = useCallback((s: SessionRow): SessionDetail => {
    const k = s.kpi
    return {
      session_id: s.session_id,
      name: s.name,
      description: null,
      params: s.params as unknown as Record<string, unknown>,
      result_summary: null,
      status: s.status,
      started_at: s.started_at,
      finished_at: s.finished_at ?? null,
      orders: {
        total: k ? Math.round(k.fulfillment_rate * 100) : 0,
        fulfilled: k ? Math.round(k.fulfillment_rate * 100 * k.fulfillment_rate) : 0,
        cancelled: k ? Math.round(k.fulfillment_rate * 100 * (1 - k.fulfillment_rate)) : 0,
        avg_fulfillment_secs: k?.avg_fulfillment_time_sec ?? null,
      },
      missions: {
        total: k ? Math.round(k.mission_success_rate * 100) : 0,
        completed: k ? Math.round(k.mission_success_rate * 100 * k.mission_success_rate) : 0,
        failed: k ? Math.round(k.mission_success_rate * 100 * (1 - k.mission_success_rate)) : 0,
        avg_duration_secs: k?.avg_fulfillment_time_sec ? k.avg_fulfillment_time_sec * 0.6 : null,
      },
      total_events: 0,
    }
  }, [])

  const toggleDetail = useCallback(async (sessionId: number) => {
    if (expandedId === sessionId) {
      setExpandedId(null)
      return
    }
    setExpandedId(sessionId)

    if (details[sessionId]) return

    setLoading(sessionId)
    try {
      const res = await fetch(`${apiBase}/api/sessions/${sessionId}/result`)
      if (res.ok) {
        const data: SessionDetail = await res.json()
        setDetails((prev) => ({ ...prev, [sessionId]: data }))
        return
      }
    } catch (e) {
      console.error('세션 상세 조회 실패:', e)
    } finally {
      setLoading(null)
    }

    // API 실패 시 목 데이터 KPI로 fallback
    const session = sessions.find((s) => s.session_id === sessionId)
    if (session) {
      setDetails((prev) => ({ ...prev, [sessionId]: buildFallback(session) }))
    }
  }, [expandedId, details, apiBase, sessions, buildFallback])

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
          const isExpanded = expandedId === s.session_id
          const detail = details[s.session_id]
          const isLoading = loading === s.session_id

          return (
            <div
              key={s.session_id}
              className={`bg-slate-800/60 rounded-xl px-4 py-3 flex flex-col gap-2 transition-colors ${
                isExpanded ? 'ring-1 ring-blue-500/30' : ''
              }`}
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
                  로봇 {s.params.robot_count}대
                </span>
                <span className="bg-slate-700/50 rounded-md px-1.5 py-0.5">
                  {s.params.order_rate_per_sec}/s
                </span>
                <span className="bg-slate-700/50 rounded-md px-1.5 py-0.5">
                  {s.params.duration_min}분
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
                  <button
                    onClick={() => toggleDetail(s.session_id)}
                    className={`ml-auto font-semibold transition-colors ${
                      isExpanded
                        ? 'text-blue-300 hover:text-blue-200'
                        : 'text-blue-400 hover:text-blue-300'
                    }`}
                  >
                    {isExpanded ? '접기 ↑' : '상세 ↓'}
                  </button>
                </div>
              )}

              {/* Expanded detail panel */}
              {isExpanded && isLoading && (
                <div className="pt-3 mt-1 border-t border-white/[0.06] text-center">
                  <span className="text-xs text-slate-500 animate-pulse">로딩 중...</span>
                </div>
              )}
              {isExpanded && detail && <SessionDetailPanel detail={detail} />}
            </div>
          )
        })}
      </div>
    </div>
  )
}
