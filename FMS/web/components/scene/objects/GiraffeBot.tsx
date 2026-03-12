'use client'

export type BotState =
  | 'CART_STATE_IDLE'
  | 'CART_STATE_MOVING'
  | 'CART_STATE_AVOIDING'
  | 'CART_STATE_WORKING'
  | 'CART_STATE_CHARGING'
  | 'CART_STATE_ERROR'

/** Cart.tsx 와 동일한 상태 타입 — StatusBadge 등에서 공유 */
export type { BotState as CartState }

const STATE_COLORS: Record<BotState, string> = {
  CART_STATE_IDLE:     '#3B82F6',
  CART_STATE_MOVING:   '#10B981',
  CART_STATE_AVOIDING: '#F59E0B',
  CART_STATE_WORKING:  '#8B5CF6',
  CART_STATE_CHARGING: '#06B6D4',
  CART_STATE_ERROR:    '#EF4444',
}

interface GiraffeBotProps {
  position?: [number, number, number]
  yaw?: number
  state?: BotState
  /** 리프트 암 높이 (0.0 ~ 1.0, 기본 0.3) */
  liftRatio?: number
  onClick?: () => void
}

export function GiraffeBot({
  position = [0, 0, 0],
  yaw = 0,
  state = 'CART_STATE_IDLE',
  liftRatio = 0.3,
  onClick,
}: GiraffeBotProps) {
  const accentColor = STATE_COLORS[state]

  // 치수 상수
  const BASE_W = 0.90   // 베이스 너비 (X)
  const BASE_D = 0.70   // 베이스 깊이 (Z)
  const BASE_H = 0.14   // 베이스 높이
  const FRAME_T = 0.05  // 프레임 두께

  const MAST_W = 0.10
  const MAST_H = 2.80   // 마스트 높이 (기린처럼 길게)
  const MAST_X = 0.30   // 마스트 X 오프셋 (뒷쪽)

  const ARM_W = 0.55    // 암 길이
  const ARM_H = 0.08    // 암 두께
  const ARM_D = 0.20    // 암 깊이

  const FORK_L = 0.50   // 포크 길이
  const FORK_T = 0.05   // 포크 두께

  // 리프트 암 Y 위치: liftRatio 0~1 → BASE_H+0.3 ~ MAST_H*0.8
  const liftY = BASE_H + 0.40 + liftRatio * (MAST_H * 0.65)

  return (
    <group
      position={position}
      rotation-y={yaw}
      onClick={(e) => { e.stopPropagation(); onClick?.() }}
    >

      {/* ── 상태 표시 바닥 광원 ── */}
      <mesh rotation-x={-Math.PI / 2} position={[0, 0.002, 0]}>
        <circleGeometry args={[0.55, 32]} />
        <meshBasicMaterial color={accentColor} transparent opacity={0.18} />
      </mesh>

      {/* ── 베이스 플랫폼 (검정 프레임) ── */}
      {/* 바닥 판 */}
      <mesh position={[0, BASE_H / 2, 0]} castShadow>
        <boxGeometry args={[BASE_W, BASE_H, BASE_D]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#1E293B" />
      </mesh>

      {/* 베이스 상단 강조선 (색상 줄) */}
      <mesh position={[0, BASE_H + 0.008, 0]}>
        <boxGeometry args={[BASE_W, 0.016, BASE_D]} />
        <meshBasicMaterial color={accentColor} />
      </mesh>

      {/* 앞쪽 프레임 가드 */}
      <mesh position={[-BASE_W / 2 + FRAME_T / 2, BASE_H / 2, 0]} castShadow>
        <boxGeometry args={[FRAME_T, BASE_H + 0.04, BASE_D - 0.06]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#0F172A" />
      </mesh>

      {/* ── 바퀴 (4개) ── */}
      {([
        [ BASE_W / 2 - 0.10,  -0.01,  BASE_D / 2 - 0.10],
        [-BASE_W / 2 + 0.10,  -0.01,  BASE_D / 2 - 0.10],
        [ BASE_W / 2 - 0.10,  -0.01, -BASE_D / 2 + 0.10],
        [-BASE_W / 2 + 0.10,  -0.01, -BASE_D / 2 + 0.10],
      ] as [number, number, number][]).map(([wx, wy, wz], i) => (
        <mesh key={`wheel-${i}`} position={[wx, wy, wz]} rotation-z={Math.PI / 2} castShadow>
          <cylinderGeometry args={[0.09, 0.09, 0.07, 16]} />
          <meshStandardMaterial roughness={1} metalness={0} color="#334155" />
        </mesh>
      ))}

      {/* ── 마스트 (수직 기둥) ── */}
      <mesh position={[MAST_X, BASE_H + MAST_H / 2, 0]} castShadow>
        <boxGeometry args={[MAST_W, MAST_H, MAST_W]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#334155" />
      </mesh>

      {/* 마스트 레일 (앞면 강조) */}
      <mesh position={[MAST_X - MAST_W / 2 - 0.01, BASE_H + MAST_H / 2, 0]}>
        <boxGeometry args={[0.02, MAST_H, 0.04]} />
        <meshBasicMaterial color="#475569" />
      </mesh>

      {/* ── 리프트 캐리지 (암 + 포크) ── */}
      {/* 암 몸통 */}
      <mesh position={[MAST_X - ARM_W / 2, liftY, 0]} castShadow>
        <boxGeometry args={[ARM_W, ARM_H, ARM_D]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#475569" />
      </mesh>

      {/* 포크 좌 */}
      <mesh
        position={[MAST_X - ARM_W - FORK_L / 2 + 0.02, liftY - ARM_H / 2 - FORK_T / 2, -ARM_D / 4]}
        castShadow
      >
        <boxGeometry args={[FORK_L, FORK_T, FORK_T + 0.02]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#64748B" />
      </mesh>

      {/* 포크 우 */}
      <mesh
        position={[MAST_X - ARM_W - FORK_L / 2 + 0.02, liftY - ARM_H / 2 - FORK_T / 2, ARM_D / 4]}
        castShadow
      >
        <boxGeometry args={[FORK_L, FORK_T, FORK_T + 0.02]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#64748B" />
      </mesh>

      {/* ── 마스트 상단 캡 ── */}
      <mesh position={[MAST_X, BASE_H + MAST_H + 0.04, 0]} castShadow>
        <boxGeometry args={[MAST_W + 0.04, 0.08, MAST_W + 0.04]} />
        <meshStandardMaterial roughness={1} metalness={0} color={accentColor} />
      </mesh>

    </group>
  )
}
