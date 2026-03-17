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

function ColumnChart({ categories }: { categories: CategoryData[] }) {
  const chartH  = 56
  const barW    = 22
  const gap     = 6
  const total   = categories.length
  const svgW    = total * (barW + gap) - gap

  return (
    <svg
      viewBox={`0 0 ${svgW} ${chartH + 18}`}
      width="100%"
      height={chartH + 18}
      style={{ overflow: 'visible' }}
    >
      {categories.map((cat, i) => {
        const h     = Math.max(2, cat.depletion_rate * chartH)
        const x     = i * (barW + gap)
        const color =
          cat.depletion_rate >= 0.9 ? '#F87171'
          : cat.depletion_rate >= 0.7 ? '#FCD34D'
          : CATEGORY_COLORS[i % CATEGORY_COLORS.length]
        return (
          <g key={cat.category_code}>
            <rect x={x} y={0} width={barW} height={chartH} rx={3} fill="#1E293B" />
            <rect x={x} y={chartH - h} width={barW} height={h} rx={3} fill={color} />
            <text
              x={x + barW / 2} y={chartH + 13}
              textAnchor="middle" fontSize={9} fill="#64748B"
            >
              {cat.category_code}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

export function InventoryCard({ data, className }: { data: InventoryData; className?: string }) {
  const hasCritical = data.categories.some((c) => c.depletion_rate >= 0.9)

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Header */}
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">재고 현황</p>
        {hasCritical && (
          <span className="text-xs text-red-400 font-semibold bg-red-950/70 border border-red-800/60 rounded-md px-2 py-0.5">
            재고 위험
          </span>
        )}
      </div>

      {/* 3 summary tiles */}
      <div className="grid grid-cols-3 gap-2">
        <div className="bg-slate-800/60 rounded-xl px-2 py-3 text-center">
          <p className="text-xl font-bold text-white leading-none tabular-nums">
            {data.total_totes.toLocaleString()}
          </p>
          <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mt-1.5">전체 토트</p>
        </div>
        <div className={`rounded-xl px-2 py-3 text-center ${data.stockout_totes > 0 ? 'bg-red-950/60' : 'bg-slate-800/60'}`}>
          <p className={`text-xl font-bold leading-none tabular-nums ${data.stockout_totes > 0 ? 'text-red-400' : 'text-white'}`}>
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

      {/* Column bar chart */}
      <div className="bg-slate-800/60 rounded-xl px-4 py-3 flex-1 flex flex-col gap-2">
        <div className="flex justify-between items-center">
          <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">카테고리 소진율</p>
          <div className="flex gap-2 text-[10px] text-slate-600">
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-sm bg-amber-400 inline-block" /> 주의
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-sm bg-red-400 inline-block" /> 위험
            </span>
          </div>
        </div>
        <div className="flex-1 flex items-end">
          <ColumnChart categories={data.categories} />
        </div>
        {/* Category name labels */}
        <div className="grid gap-1.5 mt-1" style={{ gridTemplateColumns: `repeat(${data.categories.length}, 1fr)` }}>
          {data.categories.map((cat, i) => {
            const color =
              cat.depletion_rate >= 0.9 ? '#F87171'
              : cat.depletion_rate >= 0.7 ? '#FCD34D'
              : CATEGORY_COLORS[i % CATEGORY_COLORS.length]
            return (
              <div key={cat.category_code} className="text-center">
                <p className="text-[10px] tabular-nums font-bold" style={{ color }}>
                  {(cat.depletion_rate * 100).toFixed(0)}%
                </p>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
