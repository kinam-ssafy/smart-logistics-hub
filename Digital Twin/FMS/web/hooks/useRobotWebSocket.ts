'use client'

import { useState, useEffect } from 'react'
import type { BotState } from '@/components/scene/objects/GiraffeBot'

// ─────────────────────────────────────────────────────────────────────────────
// 로봇 데이터 타입
// ─────────────────────────────────────────────────────────────────────────────
export interface RobotData {
  id:                   number
  x:                    number
  z:                    number     // ROS2 y → Three.js z
  yaw:                  number
  state:                BotState
  battery:              number     // 0~100
  liftRatio:            number
  currentMissionId:     string | null
  lastActionResult:     string | null
  lastProcessedNodeId:  string | null
}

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
// 초기(데모) 데이터 — 28대, 확장 공장 맵(W=90, D=56) 기준
// ─────────────────────────────────────────────────────────────────────────────
export const DEFAULT_ROBOTS: RobotData[] = [
  // ── CHARGING (10) ── 충전 구역 center=[30,0,18], x=[24~36], z=[14~20]
  { id:  1, x: 24, z: 14, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  12, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,                   lastProcessedNodeId: null              },
  { id:  2, x: 27, z: 14, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  38, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,                   lastProcessedNodeId: null              },
  { id:  3, x: 30, z: 14, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  55, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,                   lastProcessedNodeId: null              },
  { id:  4, x: 33, z: 14, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  72, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,                   lastProcessedNodeId: null              },
  { id:  5, x: 36, z: 14, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  88, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,                   lastProcessedNodeId: null              },
  { id:  6, x: 24, z: 19, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  45, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,                   lastProcessedNodeId: null              },
  { id:  7, x: 27, z: 19, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  91, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,                   lastProcessedNodeId: null              },
  { id:  8, x: 30, z: 19, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  67, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,                   lastProcessedNodeId: null              },
  { id:  9, x: 33, z: 19, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery:  23, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,                   lastProcessedNodeId: null              },
  { id: 10, x: 36, z: 19, yaw:  Math.PI/2,  state: 'CART_STATE_CHARGING', battery: 100, liftRatio: 0,    currentMissionId: null,          lastActionResult: null,                   lastProcessedNodeId: null              },

  // ── IDLE (4) ──
  { id: 11, x: -36, z: -14, yaw:  0,          state: 'CART_STATE_IDLE',     battery:  95, liftRatio: 0.05, currentMissionId: null,          lastActionResult: 'RESULT_SUCCESS',       lastProcessedNodeId: null              },
  { id: 12, x: -28, z:  16, yaw:  Math.PI/4,  state: 'CART_STATE_IDLE',     battery:  88, liftRatio: 0.05, currentMissionId: null,          lastActionResult: 'RESULT_SUCCESS',       lastProcessedNodeId: null              },
  { id: 13, x:  38, z: -16, yaw:  Math.PI,    state: 'CART_STATE_IDLE',     battery: 100, liftRatio: 0.05, currentMissionId: null,          lastActionResult: 'RESULT_SUCCESS',       lastProcessedNodeId: null              },
  { id: 14, x:  -4, z:  14, yaw:  0,          state: 'CART_STATE_IDLE',     battery:  81, liftRatio: 0.05, currentMissionId: null,          lastActionResult: 'RESULT_SUCCESS',       lastProcessedNodeId: 'node_drop_OUT'   },

  // ── MOVING (7) ──
  { id: 15, x: -20, z:  -6, yaw: -Math.PI/2,  state: 'CART_STATE_MOVING',   battery:  64, liftRatio: 0.15, currentMissionId: 'mission_018', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_A_005' },
  { id: 16, x:   2, z:  -8, yaw:  0,          state: 'CART_STATE_MOVING',   battery:  71, liftRatio: 0.15, currentMissionId: 'mission_023', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_B_003' },
  { id: 17, x: -10, z:   4, yaw:  Math.PI/2,  state: 'CART_STATE_MOVING',   battery:  52, liftRatio: 0.15, currentMissionId: 'mission_031', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_C_007' },
  { id: 18, x:  16, z:  -4, yaw:  Math.PI,    state: 'CART_STATE_MOVING',   battery:  83, liftRatio: 0.15, currentMissionId: 'mission_009', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_D_002' },
  { id: 19, x: -14, z:   8, yaw: -Math.PI/4,  state: 'CART_STATE_MOVING',   battery:  39, liftRatio: 0.15, currentMissionId: 'mission_042', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_A_012' },
  { id: 20, x:   8, z: -12, yaw:  Math.PI/2,  state: 'CART_STATE_MOVING',   battery:   9, liftRatio: 0.15, currentMissionId: 'mission_055', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_E_001' },
  { id: 21, x:  20, z:   4, yaw:  0,          state: 'CART_STATE_MOVING',   battery:  60, liftRatio: 0.15, currentMissionId: 'mission_061', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_F_004' },

  // ── WORKING (4) ── near shelves
  { id: 22, x: -22, z: -14, yaw:  0,          state: 'CART_STATE_WORKING',  battery:  72, liftRatio: 0.65, currentMissionId: 'mission_042', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_A_012' },
  { id: 23, x:  10, z:   4, yaw:  0,          state: 'CART_STATE_WORKING',  battery:  55, liftRatio: 0.65, currentMissionId: 'mission_031', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_D_003' },
  { id: 24, x: -10, z:  10, yaw:  0,          state: 'CART_STATE_WORKING',  battery:  63, liftRatio: 0.65, currentMissionId: 'mission_055', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_C_007' },
  { id: 25, x:  16, z:  10, yaw:  0,          state: 'CART_STATE_WORKING',  battery:  84, liftRatio: 0.65, currentMissionId: 'mission_073', lastActionResult: null,                   lastProcessedNodeId: 'node_pick_F_002' },

  // ── AVOIDING (2) ──
  { id: 26, x:  -2, z:   0, yaw:  Math.PI,    state: 'CART_STATE_AVOIDING', battery:  76, liftRatio: 0.15, currentMissionId: 'mission_027', lastActionResult: 'RESULT_PATH_BLOCKED',  lastProcessedNodeId: null              },
  { id: 27, x:   4, z:  -4, yaw: -Math.PI/2,  state: 'CART_STATE_AVOIDING', battery:  58, liftRatio: 0.15, currentMissionId: 'mission_039', lastActionResult: 'RESULT_PATH_BLOCKED',  lastProcessedNodeId: null              },

  // ── ERROR (1) ──
  { id: 28, x:  -4, z:  -8, yaw:  0,          state: 'CART_STATE_ERROR',    battery:  40, liftRatio: 0.3,  currentMissionId: 'mission_009', lastActionResult: 'RESULT_FAILED_GENERIC', lastProcessedNodeId: null             },
]

// ─────────────────────────────────────────────────────────────────────────────
// WebSocket
// ─────────────────────────────────────────────────────────────────────────────
interface CartStatusData {
  cart_id:                 number
  x?:                      number
  y?:                      number
  yaw?:                    number
  state?:                  BotState
  battery_level?:          number
  current_mission_id?:     string | null
  last_processed_node_id?: string | null
  last_action_result?:     string | null
}

interface WsMessage {
  type:       string
  data?:      CartStatusData
  event?:     string
  severity?:  string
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
      ws = new WebSocket(wsUrl!)
      ws.onopen  = () => setConnected(true)
      ws.onclose = () => {
        setConnected(false)
        retryTimer = setTimeout(connect, 3000)
      }
      ws.onerror = () => ws.close()
      ws.onmessage = (evt) => {
        try {
          const msg: WsMessage = JSON.parse(evt.data as string)
          if (msg.type !== 'cart_status' || !msg.data) return
          const d = msg.data
          setRobots((prev) => {
            const next = new Map(prev)
            const cur  = next.get(d.cart_id) ?? DEFAULT_ROBOTS.find((r) => r.id === d.cart_id)
            if (!cur) return prev
            const newState = d.state ?? cur.state
            next.set(d.cart_id, {
              ...cur,
              ...(d.x                      !== undefined && { x:                  d.x }),
              ...(d.y                      !== undefined && { z:                  d.y }),
              ...(d.yaw                    !== undefined && { yaw:                d.yaw }),
              ...(d.state                  !== undefined && { state:              d.state, liftRatio: inferLiftRatio(newState) }),
              ...(d.battery_level          !== undefined && { battery:            d.battery_level }),
              ...(d.current_mission_id     !== undefined && { currentMissionId:   d.current_mission_id }),
              ...(d.last_action_result     !== undefined && { lastActionResult:   d.last_action_result }),
              ...(d.last_processed_node_id !== undefined && { lastProcessedNodeId: d.last_processed_node_id }),
            })
            return next
          })
        } catch { /* ignore */ }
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
