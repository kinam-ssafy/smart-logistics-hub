'use client'

const W  = 2.5   // 너비 (5슬롯 × 0.5)
const D  = 0.8   // 깊이
const FH = 0.5   // 층 높이
const FLOORS = 5
const PT = 0.07  // 기둥 두께
const BT = 0.04  // 빔 두께

interface ShelfProps {
  position?: [number, number, number]
  color?: string
}

export function Shelf({ position = [0, 0, 0], color = '#475569' }: ShelfProps) {
  const totalH = FLOORS * FH

  const postXs = [-W / 2 + PT / 2, W / 2 - PT / 2]
  const postZs = [-D / 2 + PT / 2, D / 2 - PT / 2]

  // 기둥 4개 (2×2 조합)
  const posts = postXs.flatMap((x) =>
    postZs.map((z) => ({ x, z })),
  )

  return (
    <group position={position}>
      {/* 모서리 기둥 4개 */}
      {posts.map(({ x, z }) => (
        <mesh key={`post-${x}-${z}`} position={[x, totalH / 2, z]} castShadow>
          <boxGeometry args={[PT, totalH, PT]} />
          <meshStandardMaterial roughness={1} metalness={0} color={color} />
        </mesh>
      ))}

      {/* 수평 선반 빔 (바닥 포함 6개) */}
      {Array.from({ length: FLOORS + 1 }, (_, i) => (
        <mesh key={`beam-${i}`} position={[0, i * FH, 0]} castShadow>
          <boxGeometry args={[W, BT, D]} />
          <meshStandardMaterial roughness={1} metalness={0} color="#64748B" />
        </mesh>
      ))}

      {/* 상단 가로 브레이싱 */}
      <mesh position={[0, totalH - PT / 2, 0]} castShadow>
        <boxGeometry args={[W, PT, PT]} />
        <meshStandardMaterial roughness={1} metalness={0} color={color} />
      </mesh>
    </group>
  )
}
