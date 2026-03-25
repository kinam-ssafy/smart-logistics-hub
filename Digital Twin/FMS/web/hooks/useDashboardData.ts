'use client'

import { useState, useEffect, useCallback } from 'react'
import type { CartsData }         from '@/components/dashboard/CartFleetCard'
import type { MissionsData }      from '@/components/dashboard/MissionsCard'
import type { OrdersData }        from '@/components/dashboard/OrdersCard'
import type { MissionEventItem }  from '@/components/dashboard/MissionFeed'
import type { AlertItem }         from '@/components/dashboard/AlertPanel'
import type { SessionRow }        from '@/components/dashboard/SessionList'

const API = process.env.NEXT_PUBLIC_FMS_API_URL ?? ''

/** 서버 세션 응답 → 프론트엔드 SessionRow 변환 */
interface ServerSession {
  session_id: number
  name: string
  description: string | null
  params: Record<string, unknown>
  result_summary: Record<string, unknown> | null
  status: string
  started_at: string
  finished_at: string | null
}

function toSessionRow(s: ServerSession): SessionRow {
  const params = s.params as { robot_count?: number; order_rate_per_sec?: number; duration_min?: number }
  const started = new Date(s.started_at)
  const finished = s.finished_at ? new Date(s.finished_at) : undefined
  const duration_sec = finished ? Math.round((finished.getTime() - started.getTime()) / 1000) : undefined

  // result_summary에서 KPI 추출 (있으면)
  const rs = s.result_summary as Record<string, unknown> | null
  const kpi = rs ? {
    fulfillment_rate:         (rs.fulfillment_rate as number) ?? 0,
    mission_success_rate:     (rs.mission_success_rate as number) ?? 0,
    avg_robot_utilization:    (rs.avg_robot_utilization as number) ?? 0,
    avg_fulfillment_time_sec: (rs.avg_fulfillment_time_sec as number) ?? 0,
  } : undefined

  return {
    session_id: s.session_id,
    name: s.name,
    params: {
      robot_count:        params.robot_count ?? 0,
      order_rate_per_sec: params.order_rate_per_sec ?? 0,
      duration_min:       params.duration_min ?? 0,
    },
    status: s.status as SessionRow['status'],
    started_at: s.started_at,
    finished_at: s.finished_at ?? undefined,
    duration_sec,
    kpi: kpi && kpi.fulfillment_rate ? kpi : undefined,
  }
}

/** 대시보드 전체 API를 주기적으로 폴링 */
export function useDashboardData(intervalMs = 5000) {
  const [carts,    setCarts]    = useState<CartsData | null>(null)
  const [missions, setMissions] = useState<MissionsData | null>(null)
  const [orders,   setOrders]   = useState<OrdersData | null>(null)
  const [events,   setEvents]   = useState<MissionEventItem[]>([])
  const [alerts,   setAlerts]   = useState<AlertItem[]>([])
  const [sessions, setSessions] = useState<SessionRow[]>([])

  const fetchAll = useCallback(async (signal: AbortSignal) => {
    if (!API) return

    const [cRes, mRes, oRes, eRes, aRes, sRes] = await Promise.allSettled([
      fetch(`${API}/api/dashboard/carts`,    { signal }),
      fetch(`${API}/api/dashboard/missions`, { signal }),
      fetch(`${API}/api/dashboard/orders`,   { signal }),
      fetch(`${API}/api/dashboard/events`,   { signal }),
      fetch(`${API}/api/dashboard/alerts`,   { signal }),
      fetch(`${API}/api/sessions`,           { signal }),
    ])

    if (cRes.status === 'fulfilled' && cRes.value.ok) {
      setCarts(await cRes.value.json())
    }
    if (mRes.status === 'fulfilled' && mRes.value.ok) {
      setMissions(await mRes.value.json())
    }
    if (oRes.status === 'fulfilled' && oRes.value.ok) {
      setOrders(await oRes.value.json())
    }
    if (eRes.status === 'fulfilled' && eRes.value.ok) {
      setEvents(await eRes.value.json())
    }
    if (aRes.status === 'fulfilled' && aRes.value.ok) {
      setAlerts(await aRes.value.json())
    }
    if (sRes.status === 'fulfilled' && sRes.value.ok) {
      const raw: ServerSession[] = await sRes.value.json()
      setSessions(raw.map(toSessionRow))
    }
  }, [])

  useEffect(() => {
    // AbortController로 이전 배치 취소 — 요청 누적 방지
    let ctrl = new AbortController()

    async function run() {
      ctrl.abort()                       // 진행 중인 이전 배치 취소
      ctrl = new AbortController()
      await fetchAll(ctrl.signal)
    }

    run()
    const timer = setInterval(run, intervalMs)
    return () => { clearInterval(timer); ctrl.abort() }
  }, [fetchAll, intervalMs])

  return { carts, missions, orders, events, alerts, sessions }
}
