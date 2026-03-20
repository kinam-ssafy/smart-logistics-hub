'use client'

const WALL_H = 3.2   // 벽 높이
const WALL_T = 0.18  // 벽 두께

interface WallProps {
  /** 벽 길이 */
  length?: number
  /** 벽 방향: 'x' = X축 방향으로 뻗음, 'z' = Z축 방향으로 뻗음 */
  axis?: 'x' | 'z'
  position?: [number, number, number]
  /** 창문 개수 (길이에 따라 자동 배치) */
  windows?: number
}

export function Wall({
  length = 4,
  axis = 'x',
  position = [0, 0, 0],
  windows = 0,
}: WallProps) {
  const rotY = axis === 'z' ? Math.PI / 2 : 0

  // 창문 X 위치들
  const windowXs: number[] = []
  if (windows > 0) {
    const step = length / (windows + 1)
    for (let i = 1; i <= windows; i++) {
      windowXs.push(-length / 2 + step * i)
    }
  }

  return (
    <group position={position} rotation-y={rotY}>
      {/* 메인 벽체 */}
      <mesh position={[0, WALL_H / 2, 0]} castShadow receiveShadow>
        <boxGeometry args={[length, WALL_H, WALL_T]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#94A3B8" />
      </mesh>

      {/* 상단 몰딩 */}
      <mesh position={[0, WALL_H + 0.06, 0]}>
        <boxGeometry args={[length, 0.12, WALL_T + 0.04]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#64748B" />
      </mesh>

      {/* 하단 걸레받이 */}
      <mesh position={[0, 0.07, 0]}>
        <boxGeometry args={[length, 0.14, WALL_T + 0.04]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#475569" />
      </mesh>

      {/* 창문들 */}
      {windowXs.map((wx, i) => (
        <group key={`win-${i}`} position={[wx, WALL_H * 0.6, 0]}>
          {/* 창문 테두리 */}
          <mesh>
            <boxGeometry args={[0.70, 0.80, WALL_T + 0.01]} />
            <meshStandardMaterial roughness={1} metalness={0} color="#475569" />
          </mesh>
          {/* 창문 유리 */}
          <mesh>
            <boxGeometry args={[0.56, 0.66, WALL_T + 0.02]} />
            <meshBasicMaterial color="#BAE6FD" transparent opacity={0.35} />
          </mesh>
          {/* 창문 십자 프레임 */}
          <mesh>
            <boxGeometry args={[0.56, 0.05, WALL_T + 0.03]} />
            <meshStandardMaterial roughness={1} metalness={0} color="#475569" />
          </mesh>
          <mesh>
            <boxGeometry args={[0.05, 0.66, WALL_T + 0.03]} />
            <meshStandardMaterial roughness={1} metalness={0} color="#475569" />
          </mesh>
        </group>
      ))}
    </group>
  )
}
