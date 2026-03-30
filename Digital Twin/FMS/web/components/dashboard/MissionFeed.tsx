'use client'

export type MissionEventType =
  | 'MISSION_STARTED'
  | 'MISSION_COMPLETED'
  | 'MISSION_FAILED'
  | 'NODE_COMPLETED'
  | 'NODE_FAILED'

export interface MissionEventItem {
  id:         string
  event:      MissionEventType | string
  mission_id: string
  cart_id:    number
  order_id?:  number | null
  node_id?:   string | null
  action?:    string | null
  result?:    string | null
  timestamp:  string
}

const EVENT_META: Record<string, { label: string; color: string; icon: string; rowBg: string }> = {
  MISSION_STARTED:   { label: '시작',     color: 'text-blue-400',    icon: '▶', rowBg: 'hover:bg-blue-950/20'    },
  MISSION_COMPLETED: { label: '완료',     color: 'text-emerald-400', icon: '✓', rowBg: 'hover:bg-emerald-950/20' },
  MISSION_FAILED:    { label: '실패',     color: 'text-red-400',     icon: '✗', rowBg: 'hover:bg-red-950/20'     },
  NODE_COMPLETED:    { label: '노드 완료', color: 'text-slate-300',   icon: '·', rowBg: 'hover:bg-slate-800/40'   },
  NODE_FAILED:       { label: '노드 실패', color: 'text-amber-400',   icon: '!', rowBg: 'hover:bg-amber-950/20'   },
}

const RESULT_COLOR: Record<string, string> = {
  RESULT_SUCCESS:        'text-emerald-400',
  RESULT_FAILED_GENERIC: 'text-red-400',
  RESULT_PICKUP_FAILED:  'text-red-400',
  RESULT_PATH_BLOCKED:   'text-amber-400',
}

function timeAgo(iso: string) {
  const sec = Math.floor((Date.now() - new Date(iso).getTime()) / 1000)
  if (sec < 60)   return `${sec}s`
  if (sec < 3600) return `${Math.floor(sec / 60)}m`
  return `${Math.floor(sec / 3600)}h`
}

export function MissionFeed({
  events,
  maxRows = 12,
  className,
}: {
  events:    MissionEventItem[]
  maxRows?:  number
  className?: string
}) {
  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Header */}
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">미션 이벤트</p>
        <span className="flex items-center gap-1.5 text-xs text-emerald-400">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          실시간
        </span>
      </div>

      {/* Column headers */}
      <div className="flex items-center gap-2 px-2 font-mono text-[10px] font-bold tracking-widest uppercase text-slate-600 border-b border-white/[0.04] pb-2 flex-shrink-0">
        <span className="w-3 flex-shrink-0" />
        <span className="w-7 flex-shrink-0">AGO</span>
        <span className="w-7 flex-shrink-0">CART</span>
        <span className="w-20 flex-shrink-0">EVENT</span>
        <span className="flex-1">MISSION</span>
        <span className="w-20 flex-shrink-0 text-right">RESULT</span>
      </div>

      {/* Event rows */}
      <div className="flex flex-col gap-px flex-1 overflow-y-auto pr-0.5 font-mono">
        {events.length === 0 && (
          <p className="text-slate-600 text-xs text-center py-6">이벤트 없음</p>
        )}
        {events.slice(0, maxRows).map((ev) => {
          const meta = EVENT_META[ev.event] ?? {
            label: ev.event, color: 'text-slate-400', icon: '?', rowBg: 'hover:bg-slate-800/40',
          }
          const resultColor = ev.result ? (RESULT_COLOR[ev.result] ?? 'text-slate-400') : ''
          return (
            <div
              key={ev.id}
              className={`flex items-center gap-2 px-2 py-1.5 rounded-lg transition-colors ${meta.rowBg}`}
            >
              <span className={`text-sm w-3 flex-shrink-0 leading-none ${meta.color}`}>
                {meta.icon}
              </span>
              <span className="text-slate-600 text-xs flex-shrink-0 w-7 tabular-nums">
                {timeAgo(ev.timestamp)}
              </span>
              <span className="text-slate-500 text-xs flex-shrink-0 w-7 tabular-nums">
                #{ev.cart_id}
              </span>
              <span className={`text-xs font-semibold flex-shrink-0 w-20 ${meta.color}`}>
                {meta.label}
              </span>
              <span className="text-slate-400 text-xs truncate flex-1">
                {ev.mission_id}
                {ev.node_id && (
                  <span className="text-slate-600 ml-1.5">{ev.node_id}</span>
                )}
              </span>
              {ev.result && (
                <span className={`text-xs flex-shrink-0 w-20 text-right ${resultColor}`}>
                  {ev.result.replace('RESULT_', '').replace(/_/g, ' ')}
                </span>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
