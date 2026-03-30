'use client'

import { useState, useEffect } from 'react'

export interface PathNode {
  node_id: string
  sequence_order: number
  target_x: number
  target_y: number
  action: string
}

export interface ActiveMissionPath {
  cart_id: number
  mission_id: string
  status: string        // 'PENDING' | 'IN_PROGRESS'
  nodes: PathNode[]
}

/**
 * 활성 미션 경로를 주기적으로 폴링
 * nodes[].target_x, target_y = ROS 좌표
 */
export function useActivePaths(intervalMs = 5000) {
  const [paths, setPaths] = useState<ActiveMissionPath[]>([])

  useEffect(() => {
    const apiUrl = process.env.NEXT_PUBLIC_FMS_API_URL ?? ''
    let ctrl = new AbortController()

    async function fetch_paths() {
      ctrl.abort()
      ctrl = new AbortController()
      try {
        const res = await fetch(`${apiUrl}/api/missions/active`, { signal: ctrl.signal })
        if (res.ok) setPaths(await res.json())
      } catch { /* abort or network error — ignore */ }
    }

    fetch_paths()
    const timer = setInterval(fetch_paths, intervalMs)
    return () => { clearInterval(timer); ctrl.abort() }
  }, [intervalMs])

  return paths
}
