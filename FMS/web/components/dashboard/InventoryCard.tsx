'use client'

export interface CategoryData {
  category_code:  string
  name:           string
  total_totes:    number
  stockout_totes: number
  depletion_rate: number
}

export interface InventoryData {
  total_totes:      number
  stockout_totes:   number
  in_transit_totes: number
  categories:       CategoryData[]
}

const CATEGORY_COLORS = [
  '#60A5FA', '#34D399', '#A78BFA', '#FCD34D',
  '#F472B6', '#22D3EE', '#FB923C',
]

function DepletionBar({ rate, color }: { rate: number; color: string }) {
  const warn = rate >= 0.7
  const crit = rate >= 0.9
  const barColor = crit ? '#F87171' : warn ? '#FCD34D' : color
  return (
    <div className="flex items-center gap-2 mt-1">
      <div className="flex-1 h-1.5 bg-slate-700/60 rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-500"
          style={{ width: `${Math.min(100, rate * 100)}%`, background: barColor }}
        />
      </div>
      <span className="text-xs w-8 text-right tabular-nums" style={{ color: barColor }}>
        {(rate * 100).toFixed(0)}%
      </span>
    </div>
  )
}

export function InventoryCard({ data, className }: { data: InventoryData; className?: string }) {
  const hasCritical = data.categories.some((c) => c.depletion_rate >= 0.9)

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Section label + critical badge */}
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">재고 현황</p>
        {hasCritical && (
          <span className="text-xs text-red-400 font-semibold bg-red-950/70 border border-red-800/60 rounded-md px-2 py-0.5">
            재고 위험
          </span>
        )}
      </div>

      {/* 3 summary nums */}
      <div className="grid grid-cols-3 gap-2">
        <div className="bg-slate-800/60 rounded-xl px-2 py-3 text-center">
          <p className="text-xl font-bold text-white leading-none tabular-nums">
            {data.total_totes.toLocaleString()}
          </p>
          <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mt-1.5">전체 토트</p>
        </div>
        <div
          className={`rounded-xl px-2 py-3 text-center ${
            data.stockout_totes > 0 ? 'bg-red-950/60' : 'bg-slate-800/60'
          }`}
        >
          <p
            className={`text-xl font-bold leading-none tabular-nums ${
              data.stockout_totes > 0 ? 'text-red-400' : 'text-white'
            }`}
          >
            {data.stockout_totes}
          </p>
          <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mt-1.5">품절 토트</p>
        </div>
        <div className="bg-slate-800/60 rounded-xl px-2 py-3 text-center">
          <p className="text-xl font-bold text-amber-400 leading-none tabular-nums">
            {data.in_transit_totes}
          </p>
          <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mt-1.5">이동 중</p>
        </div>
      </div>

      {/* Category depletion bars */}
      <div className="flex flex-col gap-3 flex-1 overflow-y-auto pr-0.5">
        <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">카테고리별 소진율</p>
        {data.categories.map((cat, i) => {
          const color = CATEGORY_COLORS[i % CATEGORY_COLORS.length]
          const crit = cat.depletion_rate >= 0.9
          return (
            <div key={cat.category_code}>
              <div className="flex justify-between text-xs">
                <span className="text-slate-300 flex items-center gap-1.5">
                  <span
                    className="w-2 h-2 rounded-full flex-shrink-0 inline-block"
                    style={{ background: color }}
                  />
                  {cat.name}
                  {crit && (
                    <span className="text-red-400 font-bold text-[10px] bg-red-950/60 rounded-md px-1">!</span>
                  )}
                </span>
                <span className="text-slate-500 tabular-nums">
                  품절 {cat.stockout_totes} / {cat.total_totes.toLocaleString()}
                </span>
              </div>
              <DepletionBar rate={cat.depletion_rate} color={color} />
            </div>
          )
        })}
      </div>
    </div>
  )
}
