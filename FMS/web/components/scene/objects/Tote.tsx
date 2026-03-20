'use client'

const TW = 0.38
const TH = 0.30
const TD = 0.56

interface ToteProps {
  position?: [number, number, number]
  color?: string
}

export function Tote({ position = [0, 0, 0], color = '#FF2020' }: ToteProps) {
  return (
    <group position={position}>
      <mesh castShadow>
        <boxGeometry args={[TW, TH, TD]} />
        <meshStandardMaterial roughness={1} metalness={0} color={color} />
      </mesh>
      {/* 윗면 테두리 하이라이트 */}
      <mesh position={[0, TH / 2 + 0.006, 0]}>
        <boxGeometry args={[TW - 0.04, 0.012, TD - 0.04]} />
        <meshBasicMaterial color="#FFFFFF" transparent opacity={0.2} />
      </mesh>
    </group>
  )
}

/** Shelf 위 슬롯 위치 계산 헬퍼 */
export function getTotePosition(
  floor: number,  // 1~5
  slot: number,   // 1~5
): [number, number, number] {
  const slotCenters = [-1.0, -0.5, 0.0, 0.5, 1.0]
  const x = slotCenters[slot - 1]
  const y = (floor - 1) * 0.5 + 0.04 / 2 + TH / 2 + 0.01
  return [x, y, 0]
}
