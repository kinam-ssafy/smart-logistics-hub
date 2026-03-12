'use client'

import { useState, useEffect } from 'react'
import type { BotState } from '@/components/scene/objects/GiraffeBot'

// ─────────────────────────────────────────────────────────────────────────────
// 로봇 데이터 타입
//   x, z: Three.js 씬 좌표 (ROS2 x→x, ROS2 y→z 변환됨)
//   yaw: Y축 회전 (라디안)
// ─────────────────────────────────────────────────────────────────────────────
export interface RobotData {
  id:                   number
  x:                    number
  z:                    number     // ROS2 y → Three.js z
  yaw:                  number
  state:                BotState
  battery:              number     // 0~100
  liftRatio:            number     // state 기반 추론 (API에 없음)
  currentMissionId:     string | null
  lastActionResult:     string | null
  lastProcessedNodeId:  string | null
}

// state → liftRatio 추론 (서버가 내려주지 않으므로 프론트에서 결정)
function inferLiftRatio(state: BotState): number {
  switch (state) {
    case 'CART_STATE_WORKING':   return 0.65
    case 'CART_STATE_MOVING':    return 0.15
    case 'CART_STATE_AVOIDING':  return 0.15
    case 'CART_STATE_IDLE':      return 0.05
    case 'CART_STATE_CHARGING':  return 0.0
    case 'CART_STATE_ERROR':     return 0.3
    default:                     return 0.0
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// 초기(데모) 데이터 — WS 미연결 시 표시
// ─────────────────────────────────────────────────────────────────────────────
export const DEFAULT_ROBOTS: RobotData[] = [
  { id:  1, x:  12, z:  8,  yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  12, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,              lastProcessedNodeId: null },
  { id:  2, x:  16, z:  8,  yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  38, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,              lastProcessedNodeId: null },
  { id:  3, x:  20, z:  8,  yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  65, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,              lastProcessedNodeId: null },
  { id:  4, x:  12, z:  11, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  82, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,              lastProcessedNodeId: null },
  { id:  5, x:  16, z:  11, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  91, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,              lastProcessedNodeId: null },
  { id:  6, x:  20, z:  11, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  47, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,              lastProcessedNodeId: null },
  { id:  7, x:   8, z:   9, yaw: -Math.PI/2,  state: 'CART_STATE_MOVING',   battery:   9, liftRatio: 0.15, currentMissionId: null,          lastActionResult: null,              lastProcessedNodeId: null },
  { id:  8, x: -20, z:  -8, yaw:  0,          state: 'CART_STATE_IDLE',     battery:  95, liftRatio: 0.05, currentMissionId: null,          lastActionResult: 'RESULT_SUCCESS',  lastProcessedNodeId: 'node_drop_B' },
  { id:  9, x: -14, z: -10, yaw:  0,          state: 'CART_STATE_WORKING',  battery:  72, liftRatio: 0.65, currentMissionId: 'mission_042', lastActionResult: null,              lastProcessedNodeId: 'node_pick_A_012' },
  { id: 10, x: -20, z:  10, yaw:  Math.PI/4,  state: 'CART_STATE_IDLE',     battery:  88, liftRatio: 0.05, currentMissionId: null,          lastActionResult: 'RESULT_SUCCESS',  lastProcessedNodeId: null },
  { id: 11, x: -14, z:   8, yaw:  0,          state: 'CART_STATE_WORKING',  battery:  63, liftRatio: 0.65, currentMissionId: 'mission_055', lastActionResult: null,              lastProcessedNodeId: 'node_pick_C_007' },
  { id: 12, x:  14, z:  -8, yaw:  0,          state: 'CART_STATE_WORKING',  battery:  55, liftRatio: 0.65, currentMissionId: 'mission_031', lastActionResult: null,              lastProcessedNodeId: 'node_pick_D_003' },
  { id: 13, x:  20, z: -10, yaw:  0,          state: 'CART_STATE_IDLE',     battery: 100, liftRatio: 0.05, currentMissionId: null,          lastActionResult: 'RESULT_SUCCESS',  lastProcessedNodeId: null },
  { id: 14, x:  -5, z:   0, yaw: -Math.PI/2,  state: 'CART_STATE_MOVING',   battery:  71, liftRatio: 0.15, currentMissionId: 'mission_018', lastActionResult: null,              lastProcessedNodeId: 'node_pick_A_005' },
  { id: 15, x:   3, z:   0, yaw:  Math.PI,    state: 'CART_STATE_AVOIDING', battery:  64, liftRatio: 0.15, currentMissionId: 'mission_027', lastActionResult: 'RESULT_PATH_BLOCKED', lastProcessedNodeId: null },
  { id: 16, x:   7, z:  -4, yaw:  0,          state: 'CART_STATE_ERROR',    battery:  40, liftRatio: 0.3,  currentMissionId: 'mission_009', lastActionResult: 'RESULT_FAILED_GENERIC', lastProcessedNodeId: null },
]

// ─────────────────────────────────────────────────────────────────────────────
// WebSocket 메시지 형식 (API 명세 준수)
// {
//   "type": "cart_status",
//   "data": {
//     "cart_id": 1,
//     "x": 12.45,
//     "y": 8.32,               ← ROS2 평면 Y → Three.js Z 로 변환
//     "yaw": 1.57,
//     "state": "CART_STATE_MOVING",
//     "battery_level": 87.5,   ← API 필드명
//     "current_mission_id": "mission_001",
//     "last_processed_node_id": "node_pick_A_001",
//     "last_action_result": "RESULT_SUCCESS",
//     "timestamp": "..."
//   }
// }
// ─────────────────────────────────────────────────────────────────────────────
interface CartStatusData {
  cart_id:               number
  x?:                    number
  y?:                    number    // ROS2 Y → Three.js Z
  yaw?:                  number
  state?:                BotState
  battery_level?:        number
  current_mission_id?:   string | null
  last_processed_node_id?: string | null
  last_action_result?:   string | null
}

interface WsMessage {
  type: string
  data?: CartStatusData
  // mission_event / order_event / alert 등 다른 타입은 type 필드로 구분
  event?: string
  severity?: string
}

export function useRobotWebSocket(wsUrl?: string) {
  const [robots, setRobots] = useState<Map<number, RobotData>>(
    () => new Map(DEFAULT_ROBOTS.map((r) => [r.id, r])),
  )
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    if (!wsUrl) return

    let ws: WebSocket
    let retryTimer: ReturnType<typeof setTimeout>

    function connect() {
      ws = new WebSocket(wsUrl)

      ws.onopen  = () => setConnected(true)
      ws.onclose = () => {
        setConnected(false)
        retryTimer = setTimeout(connect, 3000)
      }
      ws.onerror = () => ws.close()

      ws.onmessage = (evt) => {
        try {
          const msg: WsMessage = JSON.parse(evt.data as string)

          // cart_status 메시지만 처리
          if (msg.type !== 'cart_status' || !msg.data) return

          const d = msg.data
          setRobots((prev) => {
            const next = new Map(prev)
            const cur  = next.get(d.cart_id)
                      ?? DEFAULT_ROBOTS.find((r) => r.id === d.cart_id)
            if (!cur) return prev

            const newState = d.state ?? cur.state
            next.set(d.cart_id, {
              ...cur,
              ...(d.x             !== undefined && { x:                   d.x }),
              ...(d.y             !== undefined && { z:                   d.y }),   // ROS2 y → Three.js z
              ...(d.yaw           !== undefined && { yaw:                 d.yaw }),
              ...(d.state         !== undefined && { state:               d.state, liftRatio: inferLiftRatio(d.state) }),
              ...(d.battery_level !== undefined && { battery:             d.battery_level }),
              ...(d.current_mission_id   !== undefined && { currentMissionId:    d.current_mission_id }),
              ...(d.last_action_result   !== undefined && { lastActionResult:    d.last_action_result }),
              ...(d.last_processed_node_id !== undefined && { lastProcessedNodeId: d.last_processed_node_id }),
            })
            return next
          })
        } catch { /* malformed JSON 무시 */ }
      }
    }

    connect()
    return () => {
      clearTimeout(retryTimer)
      ws?.close()
    }
  }, [wsUrl])

  return { robots, connected }
}
