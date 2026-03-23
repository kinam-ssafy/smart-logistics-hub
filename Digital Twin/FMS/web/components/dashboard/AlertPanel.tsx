'use client'

export type AlertSeverity = 'INFO' | 'WARNING' | 'CRITICAL'
export type AlertType =
  | 'PICKUP_FAILED'
  | 'PATH_BLOCKED'
  | 'BATTERY_LOW'
  | 'CART_ERROR'
  | 'HUMAN_ASSIST_REQUIRED'

export interface AlertItem {
  id:         string
  severity:   AlertSeverity
  alert_type: AlertType | string
  cart_id?:   number
  message:    string
  timestamp:  string
}

const SEV_META: Record<
  AlertSeverity,
  { label: string; borderL: string; bg: string; text: string; badge: string; dot: string }
> = {
  INFO: {
    label:   'INFO',
    borderL: 'border-l-blue-500',
    bg:      'bg-blue-950/40',
    text:    'text-blue-300',
    badge:   'bg-blue-950/70 border-blue-700/60 text-blue-300',
    dot:     'bg-blue-400',
  },
  WARNING: {
    label:   'WARN',
    borderL: 'border-l-amber-500',
    bg:      'bg-amber-950/40',
    text:    'text-amber-300',
    badge:   'bg-amber-950/70 border-amber-700/60 text-amber-300',
    dot:     'bg-amber-400',
  },
  CRITICAL: {
    label:   'CRIT',
    borderL: 'border-l-red-500',
    bg:      'bg-red-950/40',
    text:    'text-red-300',
    badge:   'bg-red-950/70 border-red-700/60 text-red-300',
    dot:     'bg-red-400',
  },
}

const TYPE_LABEL: Record<string, string> = {
  PICKUP_FAILED:         'PKG',
  PATH_BLOCKED:          'PATH',
  BATTERY_LOW:           'BATT',
  CART_ERROR:            'BOT',
  HUMAN_ASSIST_REQUIRED: 'HELP',
}

function timeAgo(iso: string) {
  const sec = Math.floor((Date.now() - new Date(iso).getTime()) / 1000)
  if (sec < 60)   return `${sec}초 전`
  if (sec < 3600) return `${Math.floor(sec / 60)}분 전`
  return `${Math.floor(sec / 3600)}시간 전`
}

export function AlertPanel({
  alerts,
  maxRows = 8,
  className,
}: {
  alerts:     AlertItem[]
  maxRows?:   number
  className?: string
}) {
  const critCount = alerts.filter((a) => a.severity === 'CRITICAL').length
  const warnCount = alerts.filter((a) => a.severity === 'WARNING').length
  const infoCount = alerts.filter((a) => a.severity === 'INFO').length

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Header */}
      <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">알림</p>

      {/* Severity count badges */}
      <div className="flex gap-2 flex-wrap">
        {critCount > 0 && (
          <span className={`text-xs border rounded-md px-2 py-0.5 font-semibold ${SEV_META.CRITICAL.badge}`}>
            <span className={`inline-block w-1.5 h-1.5 rounded-full mr-1.5 ${SEV_META.CRITICAL.dot} align-middle`} />
            {critCount} CRITICAL
          </span>
        )}
        {warnCount > 0 && (
          <span className={`text-xs border rounded-md px-2 py-0.5 font-semibold ${SEV_META.WARNING.badge}`}>
            <span className={`inline-block w-1.5 h-1.5 rounded-full mr-1.5 ${SEV_META.WARNING.dot} align-middle`} />
            {warnCount} WARN
          </span>
        )}
        {infoCount > 0 && (
          <span className={`text-xs border rounded-md px-2 py-0.5 font-semibold ${SEV_META.INFO.badge}`}>
            <span className={`inline-block w-1.5 h-1.5 rounded-full mr-1.5 ${SEV_META.INFO.dot} align-middle`} />
            {infoCount} INFO
          </span>
        )}
        {alerts.length === 0 && (
          <span className="text-xs text-slate-600 bg-slate-800/60 rounded-md px-2 py-0.5">알림 없음</span>
        )}
      </div>

      {/* Alert list */}
      <div className="flex flex-col gap-2 flex-1 overflow-y-auto pr-0.5">
        {alerts.slice(0, maxRows).map((alert) => {
          const meta  = SEV_META[alert.severity]
          const tag   = TYPE_LABEL[alert.alert_type] ?? '---'
          return (
            <div
              key={alert.id}
              className={`flex gap-3 items-start rounded-xl border-l-2 px-3 py-2.5 ${meta.borderL} ${meta.bg}`}
            >
              <span
                className={`text-[10px] font-bold rounded px-1 py-0.5 flex-shrink-0 mt-0.5 bg-slate-800/60 text-slate-400 tabular-nums leading-none`}
              >
                {tag}
              </span>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className={`text-xs font-bold rounded-md px-1.5 py-0.5 border ${meta.badge}`}>
                    {meta.label}
                  </span>
                  {alert.cart_id !== undefined && (
                    <span className="text-xs text-slate-500 bg-slate-800/60 rounded-md px-1.5 py-0.5">
                      Cart #{alert.cart_id}
                    </span>
                  )}
                  <span className="text-xs text-slate-600 ml-auto flex-shrink-0">
                    {timeAgo(alert.timestamp)}
                  </span>
                </div>
                <p className={`text-xs mt-1.5 leading-snug ${meta.text} opacity-90`}>
                  {alert.message}
                </p>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
