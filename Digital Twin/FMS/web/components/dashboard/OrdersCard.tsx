'use client'

export interface OrderItem {
  order_id:   number
  status:     'PENDING' | 'PROCESSING' | 'FULFILLED' | 'CANCELLED'
  item_count: number
  created_at: string
}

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
  orders?: OrderItem[]
}

const STATUS_META: Record<string, { label: string; color: string; bg: string; text: string }> = {
  PENDING:    { label: '대기',    color: '#FCD34D', bg: 'bg-amber-950/60',   text: 'text-amber-300'   },
  PROCESSING: { label: '처리 중', color: '#60A5FA', bg: 'bg-blue-950/60',    text: 'text-blue-300'    },
  FULFILLED:  { label: '완료',    color: '#34D399', bg: 'bg-emerald-950/60', text: 'text-emerald-300' },
  CANCELLED:  { label: '취소',    color: '#F87171', bg: 'bg-red-950/60',     text: 'text-red-300'     },
}

function timeAgo(iso: string) {
  const sec = Math.floor((Date.now() - new Date(iso).getTime()) / 1000)
  if (sec < 60)   return `${sec}초 전`
  if (sec < 3600) return `${Math.floor(sec / 60)}분 전`
  return `${Math.floor(sec / 3600)}시간 전`
}

export function OrdersCard({ data, className }: { data: OrdersData; className?: string }) {
  const rateColor =
    data.fulfillment_rate >= 0.95 ? '#34D399' : data.fulfillment_rate >= 0.85 ? '#FCD34D' : '#F87171'

  const chips = [
    { label: '처리 중', value: data.processing, color: '#60A5FA' },
    { label: '대기',    value: data.pending,    color: '#FCD34D' },
    { label: '완료',    value: data.fulfilled,  color: '#34D399' },
    { label: '취소',    value: data.cancelled,  color: '#F87171' },
  ]

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Header */}
      <div className="flex items-center justify-between flex-shrink-0">
        <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">주문 현황</p>
        <span className="text-xs font-bold text-white tabular-nums">
          총 {data.total.toLocaleString()}건
        </span>
      </div>

      {/* Compact stat chips */}
      <div className="grid grid-cols-4 gap-2 flex-shrink-0">
        {chips.map(({ label, value, color }) => (
          <div key={label} className="bg-slate-800/60 rounded-lg px-2 py-2 text-center">
            <p className="text-base font-bold leading-none tabular-nums" style={{ color }}>{value}</p>
            <p className="text-[10px] text-slate-500 mt-1">{label}</p>
          </div>
        ))}
      </div>

      {/* Fulfillment rate bar */}
      <div className="bg-slate-800/60 rounded-lg px-3 py-2 flex-shrink-0">
        <div className="flex justify-between text-xs mb-1.5">
          <span className="text-slate-400">이행률</span>
          <span className="font-bold tabular-nums" style={{ color: rateColor }}>
            {(data.fulfillment_rate * 100).toFixed(1)}%
          </span>
        </div>
        <div className="h-1.5 bg-slate-700/60 rounded-full overflow-hidden">
          <div
            className="h-full rounded-full transition-all duration-500"
            style={{ width: `${data.fulfillment_rate * 100}%`, background: rateColor }}
          />
        </div>
      </div>

      {/* Order list */}
      <div className="flex flex-col flex-1 min-h-0 overflow-hidden">
        {/* Column headers */}
        <div className="flex items-center gap-2 px-2 pb-1.5 flex-shrink-0 text-[10px] font-bold tracking-widest uppercase text-slate-600 border-b border-white/[0.04]">
          <span className="w-16 flex-shrink-0">ORDER</span>
          <span className="w-16 flex-shrink-0">STATUS</span>
          <span className="w-8 flex-shrink-0 text-right">QTY</span>
          <span className="flex-1 text-right">TIME</span>
        </div>

        <div className="flex flex-col gap-px mt-1 overflow-y-auto pr-0.5 flex-1">
          {(!data.orders || data.orders.length === 0) && (
            <p className="text-slate-600 text-xs text-center py-6">주문 없음</p>
          )}
          {data.orders?.map((order) => {
            const meta = STATUS_META[order.status] ?? {
              label: order.status, color: '#94A3B8', bg: 'bg-slate-800/60', text: 'text-slate-400',
            }
            return (
              <div
                key={order.order_id}
                className="flex items-center gap-2 px-2 py-1.5 rounded-lg hover:bg-slate-800/40 transition-colors flex-shrink-0"
              >
                <span className="text-xs text-slate-400 font-mono w-16 flex-shrink-0">
                  #{order.order_id}
                </span>
                <span
                  className={`text-[10px] font-semibold rounded-md px-1.5 py-0.5 w-16 flex-shrink-0 text-center ${meta.bg} ${meta.text}`}
                >
                  {meta.label}
                </span>
                <span className="text-xs text-slate-500 tabular-nums w-8 flex-shrink-0 text-right">
                  {order.item_count}
                </span>
                <span className="text-xs text-slate-600 flex-1 text-right tabular-nums">
                  {timeAgo(order.created_at)}
                </span>
              </div>
            )
          })}
        </div>
      </div>

      {/* Time metrics footer */}
      <div className="flex gap-3 pt-3 border-t border-white/[0.04] flex-shrink-0">
        <div className="flex-1 text-center">
          <p className="text-sm font-bold text-white tabular-nums">
            {data.avg_wait_time_sec.toFixed(1)}
            <span className="text-xs font-normal text-slate-400 ml-0.5">s</span>
          </p>
          <p className="text-[10px] tracking-widest uppercase text-slate-500 mt-0.5">평균 배정 대기</p>
        </div>
        <div className="w-px bg-white/[0.06]" />
        <div className="flex-1 text-center">
          <p className="text-sm font-bold text-white tabular-nums">
            {data.avg_fulfillment_time_sec.toFixed(1)}
            <span className="text-xs font-normal text-slate-400 ml-0.5">s</span>
          </p>
          <p className="text-[10px] tracking-widest uppercase text-slate-500 mt-0.5">평균 처리 시간</p>
        </div>
      </div>
    </div>
  )
}
