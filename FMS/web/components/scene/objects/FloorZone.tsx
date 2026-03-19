'use client'

import { Html } from '@react-three/drei'

export type ZoneType = 'normal' | 'charging' | 'restock' | 'outbound' | 'inbound' | 'error' | 'pickstation' | 'export'

interface ZoneConfig {
  color: string
  borderColor: string
  label: string
  description: string
}

export const ZONE_CONFIG: Record<ZoneType, ZoneConfig> = {
  normal:      { color: '#94A3B8', borderColor: '#475569', label: '일반 구역',       description: '로봇 이동 통로' },
  charging:    { color: '#2DD4BF', borderColor: '#0D9488', label: '충전 구역',       description: '배터리 충전 스테이션' },
  restock:     { color: '#FCD34D', borderColor: '#D97706', label: '재고 보충 구역',  description: '카테고리별 입고 버퍼' },
  outbound:    { color: '#34D399', borderColor: '#059669', label: '반출 구역',       description: '미션 완료 후 하역 장소' },
  inbound:     { color: '#60A5FA', borderColor: '#2563EB', label: '입고 구역',       description: '신규 상품 입고 처리' },
  error:       { color: '#FCA5A5', borderColor: '#EF4444', label: '오류 구역',       description: '에러 발생 처리 구역' },
  pickstation: { color: '#C4B5FD', borderColor: '#7C3AED', label: '피킹 스테이션',  description: '로봇 피킹 스테이션' },
  export:      { color: '#FED7AA', borderColor: '#EA580C', label: '반출/출하 구역', description: '출하 대기 구역' },
}

interface FloorZoneProps {
  type: ZoneType
  width?: number
  depth?: number
  position?: [number, number, number]
  showLabel?: boolean
  labelOverride?: string
}

export function FloorZone({
  type,
  width = 3,
  depth = 3,
  position = [0, 0, 0],
  showLabel = true,
  labelOverride,
}: FloorZoneProps) {
  const cfg = ZONE_CONFIG[type]
  const displayLabel = labelOverride ?? cfg.label

  return (
    <group position={position}>
      {/* 색칠된 바닥 면 — depthWrite 끔으로 z-fighting 방지 */}
      <mesh rotation-x={-Math.PI / 2} position={[0, 0.004, 0]}>
        <planeGeometry args={[width, depth]} />
        <meshBasicMaterial
          color={cfg.color}
          transparent
          opacity={0.45}
          depthWrite={false}
        />
      </mesh>

      {/* 테두리 4면 */}
      <mesh rotation-x={-Math.PI / 2} position={[0, 0.006, -depth / 2]}>
        <planeGeometry args={[width, 0.08]} />
        <meshBasicMaterial color={cfg.borderColor} depthWrite={false} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position={[0, 0.006, depth / 2]}>
        <planeGeometry args={[width, 0.08]} />
        <meshBasicMaterial color={cfg.borderColor} depthWrite={false} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position={[-width / 2, 0.006, 0]}>
        <planeGeometry args={[0.08, depth]} />
        <meshBasicMaterial color={cfg.borderColor} depthWrite={false} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position={[width / 2, 0.006, 0]}>
        <planeGeometry args={[0.08, depth]} />
        <meshBasicMaterial color={cfg.borderColor} depthWrite={false} />
      </mesh>

      {/* 레이블 — 구역 중앙 위에 빌보드 방식으로 표시 */}
      {showLabel && (
        <Html
          position={[0, 0.1, 0]}
          center
          zIndexRange={[9, 0]}
          style={{ pointerEvents: 'none' }}
        >
          <div
            style={{
              background: cfg.borderColor,
              color: '#FFFFFF',
              padding: '2px 7px',
              borderRadius: '4px',
              fontSize: '10px',
              fontWeight: 700,
              whiteSpace: 'nowrap',
              fontFamily: 'ui-monospace, monospace',
              userSelect: 'none',
              opacity: 0.92,
            }}
          >
            {displayLabel}
          </div>
        </Html>
      )}
    </group>
  )
}
