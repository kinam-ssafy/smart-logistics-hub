'use client'

import Link from 'next/link'
import { OrdersCard }     from '@/components/dashboard/OrdersCard'
import { MissionsCard }   from '@/components/dashboard/MissionsCard'
import { CartFleetCard }  from '@/components/dashboard/CartFleetCard'
import { InventoryCard }  from '@/components/dashboard/InventoryCard'
import { AlertPanel }     from '@/components/dashboard/AlertPanel'
import { MissionFeed }    from '@/components/dashboard/MissionFeed'
import { SessionControl } from '@/components/dashboard/SessionControl'
import { SessionList }    from '@/components/dashboard/SessionList'
import type { OrdersData }       from '@/components/dashboard/OrdersCard'
import type { MissionsData }     from '@/components/dashboard/MissionsCard'
import type { CartsData }        from '@/components/dashboard/CartFleetCard'
import type { InventoryData }    from '@/components/dashboard/InventoryCard'
import type { AlertItem }        from '@/components/dashboard/AlertPanel'
import type { MissionEventItem } from '@/components/dashboard/MissionFeed'
import type { SessionRow }       from '@/components/dashboard/SessionList'
import type { ActiveSession }    from '@/components/dashboard/SessionControl'

// ─────────────────────────────────────────────────────────────────────────────
// Mock 데이터 (API 명세 형식 그대로)
// ─────────────────────────────────────────────────────────────────────────────

const MOCK_ORDERS: OrdersData = {
  session_id:               1,
  total:                    450,
  pending:                  12,
  processing:               8,
  fulfilled:                425,
  cancelled:                5,
  fulfillment_rate:         0.944,
  avg_wait_time_sec:        3.2,
  avg_fulfillment_time_sec: 45.7,
}

const MOCK_MISSIONS: MissionsData = {
  session_id:           1,
  total:                520,
  pending:              5,
  in_progress:          10,
  completed:            498,
  failed:               4,
  aborted:              3,
  success_rate:         0.987,
  avg_duration_sec:     38.4,
  pickup_failures:      6,
  path_blocked_events:  3,
  human_assist_pending: 1,
}

const MOCK_CARTS: CartsData = {
  summary: {
    total:       10,
    idle:        3,
    moving:      4,
    working:     2,
    charging:    1,
    error:       0,
    avg_battery: 72.3,
  },
  carts: [
    { cart_id: 1, state: 'CART_STATE_MOVING',   battery_level: 85.2, current_mission_id: 'mission_001', missions_completed: 12 },
    { cart_id: 2, state: 'CART_STATE_MOVING',   battery_level: 63.8, current_mission_id: 'mission_002', missions_completed:  9 },
    { cart_id: 3, state: 'CART_STATE_WORKING',  battery_level: 71.1, current_mission_id: 'mission_003', missions_completed: 15 },
    { cart_id: 4, state: 'CART_STATE_WORKING',  battery_level: 44.5, current_mission_id: 'mission_004', missions_completed: 11 },
    { cart_id: 5, state: 'CART_STATE_IDLE',     battery_level: 90.0, current_mission_id: null,          missions_completed:  8 },
    { cart_id: 6, state: 'CART_STATE_IDLE',     battery_level: 95.3, current_mission_id: null,          missions_completed:  7 },
    { cart_id: 7, state: 'CART_STATE_IDLE',     battery_level: 78.6, current_mission_id: null,          missions_completed: 10 },
    { cart_id: 8, state: 'CART_STATE_MOVING',   battery_level: 52.0, current_mission_id: 'mission_008', missions_completed:  6 },
    { cart_id: 9, state: 'CART_STATE_MOVING',   battery_level: 39.2, current_mission_id: 'mission_009', missions_completed:  5 },
    { cart_id:10, state: 'CART_STATE_CHARGING', battery_level: 18.7, current_mission_id: null,          missions_completed:  4 },
  ],
}

const MOCK_INVENTORY: InventoryData = {
  total_totes:      6400,
  stockout_totes:   24,
  in_transit_totes: 3,
  categories: [
    { category_code: 'A', name: '음식/음료',   total_totes: 1600, stockout_totes:  8, depletion_rate: 0.15 },
    { category_code: 'B', name: '주방/식기',   total_totes: 1600, stockout_totes:  4, depletion_rate: 0.22 },
    { category_code: 'C', name: '생활/청소',   total_totes: 1600, stockout_totes:  6, depletion_rate: 0.68 },
    { category_code: 'D', name: '전자/IT',     total_totes:  800, stockout_totes:  3, depletion_rate: 0.91 },
    { category_code: 'E', name: '패션/의류',   total_totes:  400, stockout_totes:  2, depletion_rate: 0.44 },
    { category_code: 'F', name: '도서/미디어', total_totes:  400, stockout_totes:  1, depletion_rate: 0.30 },
  ],
}

const now = new Date()
function minsAgo(m: number) { return new Date(now.getTime() - m * 60_000).toISOString() }
function secsAgo(s: number) { return new Date(now.getTime() - s * 1_000).toISOString() }

const MOCK_ALERTS: AlertItem[] = [
  { id:'a1', severity:'CRITICAL', alert_type:'HUMAN_ASSIST_REQUIRED', cart_id:3, message:'카트 3: A_012 선반 피킹 실패, 휴먼 에러 처리 필요', timestamp: secsAgo(45) },
  { id:'a2', severity:'WARNING',  alert_type:'BATTERY_LOW',          cart_id:9, message:'카트 9: 배터리 18% — 충전 필요',                   timestamp: secsAgo(90) },
  { id:'a3', severity:'WARNING',  alert_type:'PATH_BLOCKED',         cart_id:6, message:'카트 6: 경로 차단 — 재경로 탐색 중',                timestamp: minsAgo(2)  },
  { id:'a4', severity:'WARNING',  alert_type:'PICKUP_FAILED',        cart_id:2, message:'카트 2: B_007 피킹 실패 (tote_id=2241)',            timestamp: minsAgo(5)  },
  { id:'a5', severity:'INFO',     alert_type:'BATTERY_LOW',          cart_id:4, message:'카트 4: 배터리 44% — 충전 권장',                   timestamp: minsAgo(8)  },
  { id:'a6', severity:'INFO',     alert_type:'PICKUP_FAILED',        cart_id:1, message:'카트 1: C_003 피킹 실패 — 재시도 성공',             timestamp: minsAgo(12) },
]

const MOCK_EVENTS: MissionEventItem[] = [
  { id:'e1',  event:'MISSION_COMPLETED', mission_id:'mission_042', cart_id:3,  order_id:412, node_id:null,             action:null,            result:'RESULT_SUCCESS',       timestamp: secsAgo(8)  },
  { id:'e2',  event:'NODE_COMPLETED',    mission_id:'mission_001', cart_id:1,  order_id:450, node_id:'node_pick_A_12', action:'ACTION_PICKUP', result:'RESULT_SUCCESS',       timestamp: secsAgo(15) },
  { id:'e3',  event:'NODE_FAILED',       mission_id:'mission_003', cart_id:3,  order_id:443, node_id:'node_pick_A_12', action:'ACTION_PICKUP', result:'RESULT_PICKUP_FAILED', timestamp: secsAgo(45) },
  { id:'e4',  event:'MISSION_STARTED',   mission_id:'mission_055', cart_id:5,  order_id:451, node_id:null,             action:null,            result:null,                   timestamp: secsAgo(60) },
  { id:'e5',  event:'NODE_COMPLETED',    mission_id:'mission_002', cart_id:2,  order_id:448, node_id:'node_pick_B_07', action:'ACTION_PICKUP', result:'RESULT_SUCCESS',       timestamp: secsAgo(72) },
  { id:'e6',  event:'MISSION_COMPLETED', mission_id:'mission_038', cart_id:7,  order_id:409, node_id:null,             action:null,            result:'RESULT_SUCCESS',       timestamp: minsAgo(2)  },
  { id:'e7',  event:'NODE_COMPLETED',    mission_id:'mission_009', cart_id:9,  order_id:445, node_id:'node_drop_OUT',  action:'ACTION_DROP',   result:'RESULT_SUCCESS',       timestamp: minsAgo(3)  },
  { id:'e8',  event:'MISSION_FAILED',    mission_id:'mission_031', cart_id:6,  order_id:438, node_id:null,             action:null,            result:'RESULT_PATH_BLOCKED',  timestamp: minsAgo(5)  },
  { id:'e9',  event:'MISSION_STARTED',   mission_id:'mission_056', cart_id:8,  order_id:452, node_id:null,             action:null,            result:null,                   timestamp: minsAgo(6)  },
  { id:'e10', event:'NODE_COMPLETED',    mission_id:'mission_018', cart_id:4,  order_id:435, node_id:'node_pick_C_03', action:'ACTION_PICKUP', result:'RESULT_SUCCESS',       timestamp: minsAgo(8)  },
]

const MOCK_SESSIONS: SessionRow[] = [
  {
    session_id:   1,
    name:         '로봇 10대, 초당 주문 10개',
    params:       { robot_count: 10, order_rate_per_sec: 10, duration_min: 30 },
    status:       'RUNNING',
    started_at:   minsAgo(15),
  },
  {
    session_id:   2,
    name:         '로봇 5대, 초당 주문 5개',
    params:       { robot_count: 5, order_rate_per_sec: 5, duration_min: 30 },
    status:       'COMPLETED',
    started_at:   minsAgo(75),
    finished_at:  minsAgo(45),
    duration_sec: 1800,
    kpi:          { fulfillment_rate: 0.831, mission_success_rate: 0.964, avg_robot_utilization: 0.95, avg_fulfillment_time_sec: 78.9 },
  },
  {
    session_id:   3,
    name:         '로봇 15대, 초당 주문 15개',
    params:       { robot_count: 15, order_rate_per_sec: 15, duration_min: 60 },
    status:       'COMPLETED',
    started_at:   minsAgo(200),
    finished_at:  minsAgo(140),
    duration_sec: 3600,
    kpi:          { fulfillment_rate: 0.967, mission_success_rate: 0.981, avg_robot_utilization: 0.82, avg_fulfillment_time_sec: 45.2 },
  },
  {
    session_id:   4,
    name:         '스트레스 테스트',
    params:       { robot_count: 10, order_rate_per_sec: 20, duration_min: 15 },
    status:       'ABORTED',
    started_at:   minsAgo(300),
    finished_at:  minsAgo(290),
    duration_sec: 600,
  },
]

const MOCK_ACTIVE_SESSION: ActiveSession = {
  session_id: 1,
  status:     'RUNNING',
  started_at: minsAgo(15),
  name:       '로봇 10대, 초당 주문 10개',
}

// ─────────────────────────────────────────────────────────────────────────────
// Bento section divider label (inline, does not break grid)
// ─────────────────────────────────────────────────────────────────────────────
function GridSectionLabel({ title, sub }: { title: string; sub?: string }) {
  return (
    <div className="col-span-4 flex items-baseline gap-3 pt-2">
      <h2 className="text-sm font-bold text-white">{title}</h2>
      {sub && <span className="text-xs text-slate-500">{sub}</span>}
    </div>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// Page
// ─────────────────────────────────────────────────────────────────────────────
export default function UiKit2Content() {
  return (
    <div className="min-h-screen bg-slate-950 text-white">

      {/* Sticky header */}
      <header className="sticky top-0 z-10 bg-slate-900/95 backdrop-blur border-b border-white/[0.06] px-6 py-3 flex items-center justify-between">
        <div>
          <h1 className="text-base font-bold text-white">Dashboard Component Kit</h1>
          <p className="text-xs text-slate-400 mt-0.5">FMS 대시보드 컴포넌트 · Mock 데이터 미리보기</p>
        </div>
        <div className="flex gap-3">
          <Link href="/ui-kit" className="text-xs text-slate-400 hover:text-white transition-colors">3D 맵 →</Link>
          <Link href="/"       className="text-xs text-slate-400 hover:text-white transition-colors">← 홈</Link>
        </div>
      </header>

      {/* Bento grid */}
      <main className="max-w-screen-2xl mx-auto px-6 py-8">
        <div className="grid grid-cols-4 gap-6 auto-rows-[minmax(240px,auto)]">

          {/* ── Section label: 실시간 집계 카드 ── */}
          <GridSectionLabel
            title="실시간 집계 카드"
            sub="GET /api/dashboard/* 폴링 · 1~5초 간격 갱신"
          />

          {/* Row 1-2: OrdersCard (col-span-2 row-span-2) */}
          <div className="col-span-2 row-span-2">
            <OrdersCard data={MOCK_ORDERS} className="h-full" />
          </div>

          {/* Row 1: MissionsCard (col-span-1 row-span-1) */}
          <div className="col-span-1 row-span-1">
            <MissionsCard data={MOCK_MISSIONS} className="h-full" />
          </div>

          {/* Row 1-2: AlertPanel (col-span-1 row-span-2) */}
          <div className="col-span-1 row-span-2">
            <AlertPanel alerts={MOCK_ALERTS} className="h-full" />
          </div>

          {/* Row 2: InventoryCard (col-span-1 row-span-1) */}
          <div className="col-span-1 row-span-1">
            <InventoryCard data={MOCK_INVENTORY} className="h-full" />
          </div>

          {/* ── Section label: 실시간 이벤트 피드 ── */}
          <GridSectionLabel
            title="실시간 이벤트 피드"
            sub="WebSocket · alert / mission_event"
          />

          {/* Row 3: CartFleetCard (col-span-2 row-span-1) */}
          <div className="col-span-2 row-span-1">
            <CartFleetCard data={MOCK_CARTS} className="h-full" />
          </div>

          {/* Row 3: MissionFeed (col-span-2 row-span-1) */}
          <div className="col-span-2 row-span-1">
            <MissionFeed events={MOCK_EVENTS} className="h-full" />
          </div>

          {/* ── Section label: 세션 관리 ── */}
          <GridSectionLabel
            title="세션 관리"
            sub="POST /api/sessions · PATCH /api/sessions/{id} · GET /api/sessions"
          />

          {/* Row 4: SessionControl (col-span-2 row-span-1) */}
          <div className="col-span-2 row-span-1">
            <SessionControl
              activeSession={MOCK_ACTIVE_SESSION}
              onStart={(p) => console.log('start session', p)}
              onStop={(id, s) => console.log('stop session', id, s)}
              className="h-full"
            />
          </div>

          {/* Row 4: SessionList (col-span-2 row-span-1) */}
          <div className="col-span-2 row-span-1">
            <SessionList
              sessions={MOCK_SESSIONS}
              onViewResult={(id) => console.log('view result', id)}
              className="h-full"
            />
          </div>

          {/* ── Legend ── */}
          <div className="col-span-4 pt-2">
            <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500 mb-3">
              컴포넌트 목록
            </p>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {[
                { name: 'OrdersCard',     path: 'components/dashboard/OrdersCard.tsx',     api: 'GET /api/dashboard/orders'    },
                { name: 'MissionsCard',   path: 'components/dashboard/MissionsCard.tsx',   api: 'GET /api/dashboard/missions'  },
                { name: 'CartFleetCard',  path: 'components/dashboard/CartFleetCard.tsx',  api: 'GET /api/dashboard/carts'     },
                { name: 'InventoryCard',  path: 'components/dashboard/InventoryCard.tsx',  api: 'GET /api/dashboard/inventory' },
                { name: 'AlertPanel',     path: 'components/dashboard/AlertPanel.tsx',     api: 'WS · alert'                  },
                { name: 'MissionFeed',    path: 'components/dashboard/MissionFeed.tsx',    api: 'WS · mission_event'           },
                { name: 'SessionControl', path: 'components/dashboard/SessionControl.tsx', api: 'POST/PATCH /api/sessions'     },
                { name: 'SessionList',    path: 'components/dashboard/SessionList.tsx',    api: 'GET /api/sessions'            },
              ].map(({ name, path, api }) => (
                <div
                  key={name}
                  className="bg-slate-900 border border-white/[0.06] rounded-xl p-3"
                >
                  <p className="text-sm font-bold text-white">{name}</p>
                  <p className="text-xs text-blue-400 mt-0.5">{api}</p>
                  <p className="text-xs text-slate-600 mt-1 font-mono truncate">{path}</p>
                </div>
              ))}
            </div>
          </div>

        </div>
      </main>
    </div>
  )
}
