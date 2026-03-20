'use client'

export type CartState =
  | 'CART_STATE_IDLE'
  | 'CART_STATE_MOVING'
  | 'CART_STATE_AVOIDING'
  | 'CART_STATE_WORKING'
  | 'CART_STATE_CHARGING'
  | 'CART_STATE_ERROR'

const STATE_COLORS: Record<CartState, string> = {
  CART_STATE_IDLE:     '#3B82F6',
  CART_STATE_MOVING:   '#10B981',
  CART_STATE_AVOIDING: '#F59E0B',
  CART_STATE_WORKING:  '#8B5CF6',
  CART_STATE_CHARGING: '#06B6D4',
  CART_STATE_ERROR:    '#EF4444',
}

interface CartProps {
  position?: [number, number, number]
  yaw?: number
  state?: CartState
}

export function Cart({ position = [0, 0, 0], yaw = 0, state = 'CART_STATE_IDLE' }: CartProps) {
  const color = STATE_COLORS[state]

  return (
    <group position={position} rotation-y={yaw}>
      {/* 베이스 플랫폼 */}
      <mesh position={[0, 0.13, 0]} castShadow>
        <boxGeometry args={[1.0, 0.26, 1.0]} />
        <meshStandardMaterial roughness={1} metalness={0} color={color} />
      </mesh>

      {/* 마스트 */}
      <mesh position={[0.15, 1.6, 0]} castShadow>
        <boxGeometry args={[0.13, 3.0, 0.13]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#334155" />
      </mesh>

      {/* 리프트 암 */}
      <mesh position={[-0.1, 0.85, 0]} castShadow>
        <boxGeometry args={[0.55, 0.09, 0.28]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#475569" />
      </mesh>

      {/* 바닥 원형 표시 */}
      <mesh rotation-x={-Math.PI / 2} position={[0, 0.003, 0]}>
        <circleGeometry args={[0.6, 32]} />
        <meshBasicMaterial color={color} transparent opacity={0.25} />
      </mesh>
    </group>
  )
}
