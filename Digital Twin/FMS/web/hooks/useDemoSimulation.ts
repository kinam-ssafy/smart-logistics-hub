'use client'

import { useState, useEffect, useRef } from 'react'
import { DEFAULT_ROBOTS, type RobotData } from './useRobotWebSocket'

// ─────────────────────────────────────────────────────────────────────────────
// 웨이포인트 경로 (MOVING 로봇 7대 + AVOIDING 2대)
// 씬 좌표계: X [-45~45], Z [-28~28]
// ─────────────────────────────────────────────────────────────────────────────
type WP = [number, number]

// id → 순환 경로
const MOVING_PATHS: Record<number, WP[]> = {
  15: [[-20,-6], [-10,-6], [-10, 2], [-20, 2]],
  16: [[  2,-8], [  2,-2], [ 10,-2], [ 10,-8]],
  17: [[-10, 4], [ -4, 4], [ -4,10], [-10,10]],
  18: [[ 16,-4], [ 16, 4], [ 22, 4], [ 22,-4]],
  19: [[-14, 8], [ -4, 8], [ -4,-2], [-14,-2]],
  20: [[  8,-12],[ 16,-12],[ 16,-4], [  8,-4]],
  21: [[ 20, 4], [ 28, 4], [ 28,12], [ 20,12]],
}

const AVOIDING_PATHS: Record<number, WP[]> = {
  26: [[ -2, 0], [  2, 0], [  2, 4], [ -2, 4]],
  27: [[  4,-4], [  8,-4], [  8,-8], [  4,-8]],
}

const SPEED_MOVING  = 5   // units/sec
const SPEED_AVOIDING = 2  // units/sec
const TICK_MS       = 100  // 10 Hz

interface Tracker { wpIdx: number; t: number }

// ─────────────────────────────────────────────────────────────────────────────
// useFrame 보간이 부드럽게 따라가는지 확인하는 브라우저 내 시뮬레이션 훅
// ─────────────────────────────────────────────────────────────────────────────
export function useDemoSimulation(enabled: boolean) {
  const [robots, setRobots] = useState<Map<number, RobotData>>(
    () => new Map(DEFAULT_ROBOTS.map((r) => [r.id, r])),
  )

  // 경로별 진행 상태 (렌더 트리거 없이 ref로 관리)
  const trackers = useRef<Record<number, Tracker>>({})

  useEffect(() => {
    // 비활성화 시 원래 위치로 복원
    if (!enabled) {
      setRobots(new Map(DEFAULT_ROBOTS.map((r) => [r.id, r])))
      return
    }

    // 트래커 초기화
    const allPaths = { ...MOVING_PATHS, ...AVOIDING_PATHS }
    for (const id of Object.keys(allPaths)) {
      const n = Number(id)
      const robot = DEFAULT_ROBOTS.find((r) => r.id === n)
      if (!robot) continue
      // 가장 가까운 웨이포인트에서 시작
      const path = allPaths[n]
      let bestIdx = 0, bestDist = Infinity
      path.forEach(([wx, wz], i) => {
        const d = Math.hypot(wx - robot.x, wz - robot.z)
        if (d < bestDist) { bestDist = d; bestIdx = i }
      })
      trackers.current[n] = { wpIdx: bestIdx, t: 0 }
    }

    const dt = TICK_MS / 1000

    const timer = setInterval(() => {
      setRobots((prev) => {
        const next = new Map(prev)

        function step(
          id: number,
          path: WP[],
          speed: number,
        ) {
          const robot = next.get(id)
          if (!robot) return

          const tr   = trackers.current[id]
          const from = path[tr.wpIdx]
          const toIdx = (tr.wpIdx + 1) % path.length
          const to   = path[toIdx]

          const dx   = to[0] - from[0]
          const dz   = to[1] - from[1]
          const dist = Math.hypot(dx, dz)
          if (dist === 0) return

          tr.t += (speed * dt) / dist

          // 웨이포인트 도달 → 다음으로
          if (tr.t >= 1) {
            tr.t    -= 1
            tr.wpIdx = toIdx
            const nxt = path[(toIdx + 1) % path.length]
            const ndx = nxt[0] - to[0]
            const ndz = nxt[1] - to[1]
            const yaw = Math.atan2(ndx, ndz)
            next.set(id, { ...robot, x: to[0], z: to[1], yaw })
            return
          }

          const newX = from[0] + dx * tr.t
          const newZ = from[1] + dz * tr.t
          const yaw  = Math.atan2(dx, dz)

          next.set(id, { ...robot, x: newX, z: newZ, yaw })
        }

        for (const [idStr, path] of Object.entries(MOVING_PATHS)) {
          step(Number(idStr), path, SPEED_MOVING)
        }
        for (const [idStr, path] of Object.entries(AVOIDING_PATHS)) {
          step(Number(idStr), path, SPEED_AVOIDING)
        }

        return next
      })
    }, TICK_MS)

    return () => clearInterval(timer)
  }, [enabled])

  return { robots }
}
