'use client'

import { Line } from '@react-three/drei'

interface CartPathProps {
  points?: [number, number, number][]
  color?: string
  dashed?: boolean
}

/**
 * 카트 이동 경로 라인
 * points: Three.js 씬 좌표 배열
 */
export function CartPath({
  points = [
    [0, 0.05, 0],
    [2, 0.05, 0],
    [2, 0.05, -2],
    [4, 0.05, -2],
  ],
  color = '#60A5FA',
  dashed = true,
}: CartPathProps) {
  return (
    <Line
      points={points}
      color={color}
      lineWidth={2.5}
      dashed={dashed}
      dashSize={0.25}
      gapSize={0.15}
    />
  )
}
