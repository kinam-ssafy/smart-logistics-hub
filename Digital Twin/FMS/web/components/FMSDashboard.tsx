'use client'

import { useState, useRef, memo, useCallback } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { MapControls } from '@react-three/drei'
import * as THREE from 'three'

import { Floor }                              from '@/components/scene/objects/Floor'
import { GiraffeBot }                         from '@/components/scene/objects/GiraffeBot'
import { StatusBadge }                        from '@/components/scene/objects/StatusBadge'
import { FloorZone }                          from '@/components/scene/objects/FloorZone'
import { Wall }                               from '@/components/scene/objects/Wall'
import { ShelvesInstanced, type ShelfSpec }   from '@/components/scene/objects/ShelvesInstanced'
import { TotesInstanced,   type ToteSpec  }   from '@/components/scene/objects/TotesInstanced'
import { useRobotWebSocket, type RobotData }  from '@/hooks/useRobotWebSocket'
import { useDemoSimulation }                from '@/hooks/useDemoSimulation'
import { useActivePaths, type ActiveMissionPath } from '@/hooks/useActivePaths'
import { CartPath }                         from '@/components/scene/objects/CartPath'

import { CartFleetCard, type CartsData }   from '@/components/dashboard/CartFleetCard'
import { MissionFeed }                     from '@/components/dashboard/MissionFeed'
import { MissionsCard, type MissionsData } from '@/components/dashboard/MissionsCard'
import { OrdersCard,   type OrdersData }   from '@/components/dashboard/OrdersCard'
import { AlertPanel }                      from '@/components/dashboard/AlertPanel'
import { VoiceLogPanel }                   from '@/components/dashboard/VoiceLogPanel'
import { useVoiceLogs }                    from '@/hooks/useVoiceLogs'
import { useDashboardData }                from '@/hooks/useDashboardData'
import { SessionList }                     from '@/components/dashboard/SessionList'

// ─────────────────────────────────────────────────────────────────────────────
// 공장 치수  W=160, D=84  (X: -80~80, Z: -42~42)
// 실제 창고 256선반 배치 기준
// ─────────────────────────────────────────────────────────────────────────────
const W = 160, D = 84

// ─────────────────────────────────────────────────────────────────────────────
// zone_metadata.json 좌표 → 디스플레이 좌표 변환 오프셋
// Unity 좌표 + (63.0, 108.471) = 디스플레이 좌표
// ─────────────────────────────────────────────────────────────────────────────
const ZONE_OFFSET_X = 63.0
const ZONE_OFFSET_Z = 108.471

// 좌우 반전: display_x = -(unity_x + OFFSET_X)
// 오류 구역 (ErrorZone × 4)
const ERROR_ZONES = [
  { cx: -(-23.6006  + ZONE_OFFSET_X), cz: -129.1342 + ZONE_OFFSET_Z, w: 6, d: 6, name: 'ErrorZone_1' },
  { cx: -(-101.6006 + ZONE_OFFSET_X), cz: -129.1342 + ZONE_OFFSET_Z, w: 6, d: 6, name: 'ErrorZone_2' },
  { cx: -(-23.6006  + ZONE_OFFSET_X), cz:  -91.6342 + ZONE_OFFSET_Z, w: 6, d: 6, name: 'ErrorZone_3' },
  { cx: -(-101.3506 + ZONE_OFFSET_X), cz:  -91.6342 + ZONE_OFFSET_Z, w: 6, d: 6, name: 'ErrorZone_4' },
] as const

// 충전 구역 (ChargingZone × 50 → 전체 영역 하나로 통합 표시)
// Unity X: -145.0106 ~ -105.0106, Z: -54.75 ~ -30.75
const CHARGING_AREA = {
  cx: -((-145.0106 + -105.0106) / 2 + ZONE_OFFSET_X),  // 62.0106 (좌우 반전)
  cz: (-54.75 + -30.75) / 2 + ZONE_OFFSET_Z,            // 65.721
  w: 40,
  d: 24,
}

// 피킹 스테이션 (PickStation × 14)
// 좌우 반전 적용, rotation_y=270인 경우 width=size_z, depth=size_x
const PICK_STATIONS = [
  { cx: -(-10.2493  + ZONE_OFFSET_X), cz: -155.8449 + ZONE_OFFSET_Z, w: 14, d:  6, name: 'PickStation_A_1' },
  { cx: -(  9.7507  + ZONE_OFFSET_X), cz: -155.8449 + ZONE_OFFSET_Z, w: 14, d:  6, name: 'PickStation_A_2' },
  { cx: -( 28.2049  + ZONE_OFFSET_X), cz: -150.0893 + ZONE_OFFSET_Z, w:  6, d: 14, name: 'PickStation_A_3' },
  { cx: -( 28.2049  + ZONE_OFFSET_X), cz: -136.0893 + ZONE_OFFSET_Z, w:  6, d: 14, name: 'PickStation_A_4' },
  { cx: -( 28.2049  + ZONE_OFFSET_X), cz:  -94.0893 + ZONE_OFFSET_Z, w:  6, d: 14, name: 'PickStation_C_1' },
  { cx: -( 28.2049  + ZONE_OFFSET_X), cz:  -80.0893 + ZONE_OFFSET_Z, w:  6, d: 14, name: 'PickStation_C_2' },
  { cx: -( 28.2049  + ZONE_OFFSET_X), cz: -108.0893 + ZONE_OFFSET_Z, w:  6, d: 14, name: 'PickStation_D_1' },
  { cx: -( 28.2049  + ZONE_OFFSET_X), cz: -122.0893 + ZONE_OFFSET_Z, w:  6, d: 14, name: 'PickStation_D_2' },
  { cx: -(-30.2493  + ZONE_OFFSET_X), cz: -155.8449 + ZONE_OFFSET_Z, w: 14, d:  6, name: 'PickStation_A_5' },
  { cx: -(-50.2493  + ZONE_OFFSET_X), cz: -155.8449 + ZONE_OFFSET_Z, w: 14, d:  6, name: 'PickStation_B_1' },
  { cx: -(-70.2493  + ZONE_OFFSET_X), cz: -155.8449 + ZONE_OFFSET_Z, w: 14, d:  6, name: 'PickStation_B_2' },
  { cx: -(-90.2493  + ZONE_OFFSET_X), cz: -155.8449 + ZONE_OFFSET_Z, w: 14, d:  6, name: 'PickStation_G_1' },
  { cx: -(-110.2493 + ZONE_OFFSET_X), cz: -155.8449 + ZONE_OFFSET_Z, w: 14, d:  6, name: 'PickStation_E_1' },
  { cx: -(-130.2493 + ZONE_OFFSET_X), cz: -155.8449 + ZONE_OFFSET_Z, w: 14, d:  6, name: 'PickStation_F_1' },
] as const

// 반출 구역 (ExportZone × 1)
const EXPORT_ZONE = {
  cx: -(-152.2391 + ZONE_OFFSET_X),  // 89.2391 (좌우 반전)
  cz: -148.4887 + ZONE_OFFSET_Z,     // -40.0177
  w: 10,
  d: 24,
}

// 구역 렌더링 컴포넌트
function WarehouseZones() {
  return (
    <>
      {/* 충전 구역 (50개 통합) */}
      <FloorZone
        type="charging"
        width={CHARGING_AREA.w} depth={CHARGING_AREA.d}
        position={[CHARGING_AREA.cx, 0, CHARGING_AREA.cz]}
        showLabel
        labelOverride="충전 구역 (50슬롯)"
      />

      {/* 오류 구역 (4개) */}
      {ERROR_ZONES.map((z, i) => (
        <FloorZone
          key={z.name}
          type="error"
          width={z.w} depth={z.d}
          position={[z.cx, 0, z.cz]}
          showLabel={i === 0}
          labelOverride="오류 처리 구역"
        />
      ))}

      {/* 피킹 스테이션 (14개) — 남쪽 첫번째/동쪽 첫번째만 레이블 표시 */}
      {PICK_STATIONS.map((z, i) => (
        <FloorZone
          key={z.name}
          type="pickstation"
          width={z.w} depth={z.d}
          position={[z.cx, 0, z.cz]}
          showLabel={i === 0 || i === 2}
          labelOverride={i === 0 ? '피킹 스테이션 (남)' : '피킹 스테이션 (동)'}
        />
      ))}

      {/* 반출/출하 구역 */}
      <FloorZone
        type="export"
        width={EXPORT_ZONE.w} depth={EXPORT_ZONE.d}
        position={[EXPORT_ZONE.cx, 0, EXPORT_ZONE.cz]}
        showLabel
        labelOverride="반출/출하 구역"
      />
    </>
  )
}

// 외부 경계 상수 — 모든 구역(피킹·충전·반출·오류)을 포함
const OB = { W: 230, N: -65, S: 90, L: -115, R: 115 } // OB.cz = (N+S)/2 = 12.5, depth = 155

function FactoryBorder() {
  const Y = 0.012, T = 0.18
  const { W: OW, N, S, L, R } = OB
  const depth = S - N        // 155
  const cz    = (N + S) / 2  // 12.5

  type V3 = [number, number, number]
  return (
    <>
      {/* 내부 공장 건물 경계 (가는 선) */}
      {([
        { pos: [    0, Y, -D/2] as V3, size: [W+T, 0.02, T*0.6] as V3 },
        { pos: [    0, Y,  D/2] as V3, size: [W+T, 0.02, T*0.6] as V3 },
        { pos: [-W/2, Y,     0] as V3, size: [T*0.6, 0.02, D+T] as V3 },
        { pos: [ W/2, Y,     0] as V3, size: [T*0.6, 0.02, D+T] as V3 },
      ]).map(({ pos, size }, i) => (
        <mesh key={`inner-${i}`} position={pos}>
          <boxGeometry args={size} />
          <meshBasicMaterial color="#475569" />
        </mesh>
      ))}

      {/* 외부 전체 구역 경계 (굵은 선) */}
      {([
        { pos: [     0, Y,  N ] as V3, size: [OW+T, 0.04, T] as V3 },
        { pos: [     0, Y,  S ] as V3, size: [OW+T, 0.04, T] as V3 },
        { pos: [     L, Y, cz ] as V3, size: [T, 0.04, depth+T] as V3 },
        { pos: [     R, Y, cz ] as V3, size: [T, 0.04, depth+T] as V3 },
      ]).map(({ pos, size }, i) => (
        <mesh key={`outer-${i}`} position={pos}>
          <boxGeometry args={size} />
          <meshBasicMaterial color="#0F172A" />
        </mesh>
      ))}
    </>
  )
}

const DynamicRobot = memo(function DynamicRobot({ data, selected, onToggle }: {
  data: RobotData; selected: boolean; onToggle: () => void
}) {
  const groupRef = useRef<THREE.Group>(null!)
  const target   = useRef({ x: data.x, z: data.z, yaw: data.yaw })
  target.current = { x: data.x, z: data.z, yaw: data.yaw }

  useFrame((_, delta) => {
    if (!groupRef.current) return
    const t = Math.min(1, delta * 6)
    groupRef.current.position.x += (target.current.x - groupRef.current.position.x) * t
    groupRef.current.position.z += (target.current.z - groupRef.current.position.z) * t
    let dy = target.current.yaw - groupRef.current.rotation.y
    while (dy >  Math.PI) dy -= 2 * Math.PI
    while (dy < -Math.PI) dy += 2 * Math.PI
    groupRef.current.rotation.y += dy * t
  })

  return (
    <group ref={groupRef} position={[data.x, 0, data.z]}>
      <GiraffeBot state={data.state} position={[0,0,0]} yaw={0} liftRatio={data.liftRatio} onClick={onToggle} />
      {selected && (
        <StatusBadge
          state={data.state} cartId={data.id} battery={data.battery}
          currentMissionId={data.currentMissionId}
          lastActionResult={data.lastActionResult}
          lastProcessedNodeId={data.lastProcessedNodeId}
          position={[0, 4.5, 0]}
          onClose={onToggle}
        />
      )}
    </group>
  )
}, (prev, next) =>
  prev.selected === next.selected &&
  prev.data.state === next.data.state &&
  prev.data.liftRatio === next.data.liftRatio &&
  prev.data.x === next.data.x &&
  prev.data.z === next.data.z &&
  prev.data.yaw === next.data.yaw &&
  prev.data.battery === next.data.battery &&
  prev.data.currentMissionId === next.data.currentMissionId
)

// ─── 실제 창고 256개 선반 (Unity 좌표 변환: +63.0, +108.471) ───
// 카테고리별 색상: A=빨강, B=주황, C=노랑, D=초록, E=파랑, F=보라, G=분홍
const WAREHOUSE_SHELVES: Array<{ x: number; z: number; color: string }> = [
  { x:       5, z:  -34.125, color: '#EF4444' },
  { x:      14, z:  -34.125, color: '#EF4444' },
  { x:      23, z:  -34.125, color: '#EF4444' },
  { x:      32, z:  -34.125, color: '#EF4444' },
  { x:      46, z:  -34.125, color: '#EF4444' },
  { x:      55, z:  -34.125, color: '#EF4444' },
  { x:      64, z:  -34.125, color: '#EF4444' },
  { x:      73, z:  -34.125, color: '#EF4444' },
  { x:       5, z:  -30.125, color: '#EF4444' },
  { x:      14, z:  -30.125, color: '#EF4444' },
  { x:      23, z:  -30.125, color: '#EF4444' },
  { x:      32, z:  -30.125, color: '#EF4444' },
  { x:      46, z:  -30.125, color: '#EF4444' },
  { x:      55, z:  -30.125, color: '#EF4444' },
  { x:      64, z:  -30.125, color: '#EF4444' },
  { x:      73, z:  -30.125, color: '#EF4444' },
  { x:       5, z:  -26.125, color: '#EF4444' },
  { x:      14, z:  -26.125, color: '#EF4444' },
  { x:      23, z:  -26.125, color: '#EF4444' },
  { x:      32, z:  -26.125, color: '#EF4444' },
  { x:      46, z:  -26.125, color: '#EF4444' },
  { x:      55, z:  -26.125, color: '#EF4444' },
  { x:      64, z:  -26.125, color: '#EF4444' },
  { x:      73, z:  -26.125, color: '#EF4444' },
  { x:       5, z:  -22.125, color: '#EF4444' },
  { x:      14, z:  -22.125, color: '#EF4444' },
  { x:      23, z:  -22.125, color: '#EF4444' },
  { x:      32, z:  -22.125, color: '#EF4444' },
  { x:      46, z:  -22.125, color: '#EF4444' },
  { x:      55, z:  -22.125, color: '#EF4444' },
  { x:      64, z:  -22.125, color: '#EF4444' },
  { x:      73, z:  -22.125, color: '#EF4444' },
  { x:      46, z:  -13.625, color: '#EF4444' },
  { x:      55, z:  -13.625, color: '#EF4444' },
  { x:      64, z:  -13.625, color: '#EF4444' },
  { x:      73, z:  -13.625, color: '#EF4444' },
  { x:       5, z:  -13.375, color: '#EF4444' },
  { x:      14, z:  -13.375, color: '#EF4444' },
  { x:      23, z:  -13.375, color: '#EF4444' },
  { x:      32, z:  -13.375, color: '#EF4444' },
  { x:      46, z:   -9.625, color: '#EF4444' },
  { x:      55, z:   -9.625, color: '#EF4444' },
  { x:      64, z:   -9.625, color: '#EF4444' },
  { x:      73, z:   -9.625, color: '#EF4444' },
  { x:       5, z:   -9.375, color: '#EF4444' },
  { x:      14, z:   -9.375, color: '#EF4444' },
  { x:      23, z:   -9.375, color: '#EF4444' },
  { x:      32, z:   -9.375, color: '#EF4444' },
  { x:      46, z:   -5.625, color: '#EF4444' },
  { x:      55, z:   -5.625, color: '#EF4444' },
  { x:      64, z:   -5.625, color: '#EF4444' },
  { x:      73, z:   -5.625, color: '#EF4444' },
  { x:       5, z:   -5.375, color: '#EF4444' },
  { x:      14, z:   -5.375, color: '#EF4444' },
  { x:      23, z:   -5.375, color: '#EF4444' },
  { x:      32, z:   -5.375, color: '#EF4444' },
  { x:      46, z:   -1.625, color: '#EF4444' },
  { x:      55, z:   -1.625, color: '#EF4444' },
  { x:      64, z:   -1.625, color: '#EF4444' },
  { x:      73, z:   -1.625, color: '#EF4444' },
  { x:       5, z:   -1.375, color: '#EF4444' },
  { x:      14, z:   -1.375, color: '#EF4444' },
  { x:      23, z:   -1.375, color: '#EF4444' },
  { x:      32, z:   -1.375, color: '#EF4444' },
  { x:     -73, z:  -34.125, color: '#F97316' },
  { x:     -64, z:  -34.125, color: '#F97316' },
  { x:     -55, z:  -34.125, color: '#F97316' },
  { x:     -46, z:  -34.125, color: '#F97316' },
  { x:     -32, z:  -34.125, color: '#F97316' },
  { x:     -23, z:  -34.125, color: '#F97316' },
  { x:     -14, z:  -34.125, color: '#F97316' },
  { x:      -5, z:  -34.125, color: '#F97316' },
  { x:     -73, z:  -30.125, color: '#F97316' },
  { x:     -64, z:  -30.125, color: '#F97316' },
  { x:     -55, z:  -30.125, color: '#F97316' },
  { x:     -46, z:  -30.125, color: '#F97316' },
  { x:     -32, z:  -30.125, color: '#F97316' },
  { x:     -23, z:  -30.125, color: '#F97316' },
  { x:     -14, z:  -30.125, color: '#F97316' },
  { x:      -5, z:  -30.125, color: '#F97316' },
  { x:     -73, z:  -26.125, color: '#F97316' },
  { x:     -64, z:  -26.125, color: '#F97316' },
  { x:     -55, z:  -26.125, color: '#F97316' },
  { x:     -46, z:  -26.125, color: '#F97316' },
  { x:     -32, z:  -26.125, color: '#F97316' },
  { x:     -23, z:  -26.125, color: '#F97316' },
  { x:     -14, z:  -26.125, color: '#F97316' },
  { x:      -5, z:  -26.125, color: '#F97316' },
  { x:     -73, z:  -22.125, color: '#F97316' },
  { x:     -64, z:  -22.125, color: '#F97316' },
  { x:     -55, z:  -22.125, color: '#F97316' },
  { x:     -46, z:  -22.125, color: '#F97316' },
  { x:     -32, z:  -22.125, color: '#F97316' },
  { x:     -23, z:  -22.125, color: '#F97316' },
  { x:     -14, z:  -22.125, color: '#F97316' },
  { x:      -5, z:  -22.125, color: '#F97316' },
  { x:     -32, z:  -13.625, color: '#F97316' },
  { x:     -23, z:  -13.625, color: '#F97316' },
  { x:     -14, z:  -13.625, color: '#F97316' },
  { x:      -5, z:  -13.625, color: '#F97316' },
  { x:     -32, z:   -9.625, color: '#F97316' },
  { x:     -23, z:   -9.625, color: '#F97316' },
  { x:     -14, z:   -9.625, color: '#F97316' },
  { x:      -5, z:   -9.625, color: '#F97316' },
  { x:     -32, z:   -5.625, color: '#F97316' },
  { x:     -23, z:   -5.625, color: '#F97316' },
  { x:     -14, z:   -5.625, color: '#F97316' },
  { x:      -5, z:   -5.625, color: '#F97316' },
  { x:     -32, z:   -1.625, color: '#F97316' },
  { x:     -23, z:   -1.625, color: '#F97316' },
  { x:     -14, z:   -1.625, color: '#F97316' },
  { x:      -5, z:   -1.625, color: '#F97316' },
  { x:      46, z:    3.375, color: '#EAB308' },
  { x:      55, z:    3.375, color: '#EAB308' },
  { x:      64, z:    3.375, color: '#EAB308' },
  { x:      73, z:    3.375, color: '#EAB308' },
  { x:      46, z:    7.375, color: '#EAB308' },
  { x:      55, z:    7.375, color: '#EAB308' },
  { x:      64, z:    7.375, color: '#EAB308' },
  { x:      73, z:    7.375, color: '#EAB308' },
  { x:      46, z:   11.375, color: '#EAB308' },
  { x:      55, z:   11.375, color: '#EAB308' },
  { x:      64, z:   11.375, color: '#EAB308' },
  { x:      73, z:   11.375, color: '#EAB308' },
  { x:      46, z:   15.375, color: '#EAB308' },
  { x:      55, z:   15.375, color: '#EAB308' },
  { x:      64, z:   15.375, color: '#EAB308' },
  { x:      73, z:   15.375, color: '#EAB308' },
  { x:      46, z:   23.875, color: '#EAB308' },
  { x:      55, z:   23.875, color: '#EAB308' },
  { x:      64, z:   23.875, color: '#EAB308' },
  { x:      73, z:   23.875, color: '#EAB308' },
  { x:      46, z:   27.875, color: '#EAB308' },
  { x:      55, z:   27.875, color: '#EAB308' },
  { x:      64, z:   27.875, color: '#EAB308' },
  { x:      73, z:   27.875, color: '#EAB308' },
  { x:      46, z:   31.875, color: '#EAB308' },
  { x:      55, z:   31.875, color: '#EAB308' },
  { x:      64, z:   31.875, color: '#EAB308' },
  { x:      73, z:   31.875, color: '#EAB308' },
  { x:      46, z:   35.875, color: '#EAB308' },
  { x:      55, z:   35.875, color: '#EAB308' },
  { x:      64, z:   35.875, color: '#EAB308' },
  { x:      73, z:   35.875, color: '#EAB308' },
  { x:       5, z:    3.375, color: '#22C55E' },
  { x:      14, z:    3.375, color: '#22C55E' },
  { x:      23, z:    3.375, color: '#22C55E' },
  { x:      32, z:    3.375, color: '#22C55E' },
  { x:       5, z:    7.375, color: '#22C55E' },
  { x:      14, z:    7.375, color: '#22C55E' },
  { x:      23, z:    7.375, color: '#22C55E' },
  { x:      32, z:    7.375, color: '#22C55E' },
  { x:       5, z:   11.375, color: '#22C55E' },
  { x:      14, z:   11.375, color: '#22C55E' },
  { x:      23, z:   11.375, color: '#22C55E' },
  { x:      32, z:   11.375, color: '#22C55E' },
  { x:       5, z:   15.375, color: '#22C55E' },
  { x:      14, z:   15.375, color: '#22C55E' },
  { x:      23, z:   15.375, color: '#22C55E' },
  { x:      32, z:   15.375, color: '#22C55E' },
  { x:       5, z:   24.125, color: '#22C55E' },
  { x:      14, z:   24.125, color: '#22C55E' },
  { x:      23, z:   24.125, color: '#22C55E' },
  { x:      32, z:   24.125, color: '#22C55E' },
  { x:       5, z:   28.125, color: '#22C55E' },
  { x:      14, z:   28.125, color: '#22C55E' },
  { x:      23, z:   28.125, color: '#22C55E' },
  { x:      32, z:   28.125, color: '#22C55E' },
  { x:       5, z:   32.125, color: '#22C55E' },
  { x:      14, z:   32.125, color: '#22C55E' },
  { x:      23, z:   32.125, color: '#22C55E' },
  { x:      32, z:   32.125, color: '#22C55E' },
  { x:       5, z:   36.125, color: '#22C55E' },
  { x:      14, z:   36.125, color: '#22C55E' },
  { x:      23, z:   36.125, color: '#22C55E' },
  { x:      32, z:   36.125, color: '#22C55E' },
  { x:  -31.75, z:    3.375, color: '#3B82F6' },
  { x:  -22.75, z:    3.375, color: '#3B82F6' },
  { x:  -13.75, z:    3.375, color: '#3B82F6' },
  { x:   -4.75, z:    3.375, color: '#3B82F6' },
  { x:  -31.75, z:    7.375, color: '#3B82F6' },
  { x:  -22.75, z:    7.375, color: '#3B82F6' },
  { x:  -13.75, z:    7.375, color: '#3B82F6' },
  { x:   -4.75, z:    7.375, color: '#3B82F6' },
  { x:  -31.75, z:   11.375, color: '#3B82F6' },
  { x:  -22.75, z:   11.375, color: '#3B82F6' },
  { x:  -13.75, z:   11.375, color: '#3B82F6' },
  { x:   -4.75, z:   11.375, color: '#3B82F6' },
  { x:  -31.75, z:   15.375, color: '#3B82F6' },
  { x:  -22.75, z:   15.375, color: '#3B82F6' },
  { x:  -13.75, z:   15.375, color: '#3B82F6' },
  { x:   -4.75, z:   15.375, color: '#3B82F6' },
  { x:  -31.75, z:   23.875, color: '#3B82F6' },
  { x:  -22.75, z:   23.875, color: '#3B82F6' },
  { x:  -13.75, z:   23.875, color: '#3B82F6' },
  { x:   -4.75, z:   23.875, color: '#3B82F6' },
  { x:  -31.75, z:   27.875, color: '#3B82F6' },
  { x:  -22.75, z:   27.875, color: '#3B82F6' },
  { x:  -13.75, z:   27.875, color: '#3B82F6' },
  { x:   -4.75, z:   27.875, color: '#3B82F6' },
  { x:  -31.75, z:   31.875, color: '#3B82F6' },
  { x:  -22.75, z:   31.875, color: '#3B82F6' },
  { x:  -13.75, z:   31.875, color: '#3B82F6' },
  { x:   -4.75, z:   31.875, color: '#3B82F6' },
  { x:  -31.75, z:   35.875, color: '#3B82F6' },
  { x:  -22.75, z:   35.875, color: '#3B82F6' },
  { x:  -13.75, z:   35.875, color: '#3B82F6' },
  { x:   -4.75, z:   35.875, color: '#3B82F6' },
  { x:  -72.75, z:    3.375, color: '#8B5CF6' },
  { x:  -63.75, z:    3.375, color: '#8B5CF6' },
  { x:  -54.75, z:    3.375, color: '#8B5CF6' },
  { x:  -45.75, z:    3.375, color: '#8B5CF6' },
  { x:  -72.75, z:    7.375, color: '#8B5CF6' },
  { x:  -63.75, z:    7.375, color: '#8B5CF6' },
  { x:  -54.75, z:    7.375, color: '#8B5CF6' },
  { x:  -45.75, z:    7.375, color: '#8B5CF6' },
  { x:  -72.75, z:   11.375, color: '#8B5CF6' },
  { x:  -63.75, z:   11.375, color: '#8B5CF6' },
  { x:  -54.75, z:   11.375, color: '#8B5CF6' },
  { x:  -45.75, z:   11.375, color: '#8B5CF6' },
  { x:  -72.75, z:   15.375, color: '#8B5CF6' },
  { x:  -63.75, z:   15.375, color: '#8B5CF6' },
  { x:  -54.75, z:   15.375, color: '#8B5CF6' },
  { x:  -45.75, z:   15.375, color: '#8B5CF6' },
  { x:  -72.75, z:   24.125, color: '#8B5CF6' },
  { x:  -63.75, z:   24.125, color: '#8B5CF6' },
  { x:  -54.75, z:   24.125, color: '#8B5CF6' },
  { x:  -45.75, z:   24.125, color: '#8B5CF6' },
  { x:  -72.75, z:   28.125, color: '#8B5CF6' },
  { x:  -63.75, z:   28.125, color: '#8B5CF6' },
  { x:  -54.75, z:   28.125, color: '#8B5CF6' },
  { x:  -45.75, z:   28.125, color: '#8B5CF6' },
  { x:  -72.75, z:   32.125, color: '#8B5CF6' },
  { x:  -63.75, z:   32.125, color: '#8B5CF6' },
  { x:  -54.75, z:   32.125, color: '#8B5CF6' },
  { x:  -45.75, z:   32.125, color: '#8B5CF6' },
  { x:  -72.75, z:   36.125, color: '#8B5CF6' },
  { x:  -63.75, z:   36.125, color: '#8B5CF6' },
  { x:  -54.75, z:   36.125, color: '#8B5CF6' },
  { x:  -45.75, z:   36.125, color: '#8B5CF6' },
  { x:     -73, z:  -13.375, color: '#EC4899' },
  { x:     -64, z:  -13.375, color: '#EC4899' },
  { x:     -55, z:  -13.375, color: '#EC4899' },
  { x:     -46, z:  -13.375, color: '#EC4899' },
  { x:     -73, z:   -9.375, color: '#EC4899' },
  { x:     -64, z:   -9.375, color: '#EC4899' },
  { x:     -55, z:   -9.375, color: '#EC4899' },
  { x:     -46, z:   -9.375, color: '#EC4899' },
  { x:     -73, z:   -5.375, color: '#EC4899' },
  { x:     -64, z:   -5.375, color: '#EC4899' },
  { x:     -55, z:   -5.375, color: '#EC4899' },
  { x:     -46, z:   -5.375, color: '#EC4899' },
  { x:     -73, z:   -1.375, color: '#EC4899' },
  { x:     -64, z:   -1.375, color: '#EC4899' },
  { x:     -55, z:   -1.375, color: '#EC4899' },
  { x:     -46, z:   -1.375, color: '#EC4899' },
]

// ─── InstancedMesh 용 스펙 (좌우 반전: x → -x, z 오프셋 적용) ───
const SHELF_Z_OFFSET = -2
const SHELF_SPECS: ShelfSpec[] = WAREHOUSE_SHELVES.map(({ x, z }) => ({ x: -x, z: z + SHELF_Z_OFFSET }))

const TOTE_SPECS: ToteSpec[] = WAREHOUSE_SHELVES.flatMap(({ x, z, color }) =>
  [1, 2, 3, 4, 5].flatMap((floor) =>
    [1, 2, 3, 4, 5].map((slot): ToteSpec => ({ x: -x, z: z + SHELF_Z_OFFSET, floor, slot, color })),
  ),
)

// 로봇별 경로 색상 팔레트 (cart_id 기준 순환)
const CART_PATH_PALETTE = [
  '#34D399', // emerald
  '#60A5FA', // blue
  '#F472B6', // pink
  '#FBBF24', // amber
  '#A78BFA', // violet
  '#FB923C', // orange
  '#22D3EE', // cyan
  '#86EFAC', // light green
  '#FCA5A5', // light red
  '#93C5FD', // light blue
  '#F9A8D4', // light pink
  '#FDE68A', // light yellow
]
function cartPathColor(cartId: number): string {
  return CART_PATH_PALETTE[(cartId - 1) % CART_PATH_PALETTE.length]
}

// ── 정적 씬: 마운트 후 리렌더 없음 ──────────────────────────────────────────
const StaticScene = memo(function StaticScene() {
  return (
    <>
      <ambientLight intensity={1.0} />
      <directionalLight
        position={[60, 100, 40]} intensity={0.8} castShadow
        shadow-mapSize-width={1024} shadow-mapSize-height={1024}
        shadow-camera-left={-90}  shadow-camera-right={90}
        shadow-camera-top={50}    shadow-camera-bottom={-50}
      />
      <Floor size={300} />
      <FactoryBorder />
      <Wall length={OB.W}  axis="x" position={[      0, 0, OB.N     ]} windows={20} />
      <Wall length={50}    axis="z" position={[OB.L,  0, OB.N + 25  ]} windows={4}  />
      <Wall length={50}    axis="z" position={[OB.R,  0, OB.N + 25  ]} windows={4}  />
      <WarehouseZones />
      <ShelvesInstanced specs={SHELF_SPECS} />
      <TotesInstanced   specs={TOTE_SPECS} />
    </>
  )
})

// ── 경로 레이어: activePaths 바뀔 때만 리렌더 (폴링 주기 ~3s) ────────────────
const PathsLayer = memo(function PathsLayer({ activePaths }: { activePaths: ActiveMissionPath[] }) {
  return (
    <>
      {activePaths.map((mp) => {
        const pts: [number, number, number][] = mp.nodes.map((n) => [
          n.target_y + 85.772614,
          0.05,
          n.target_x + 43.149,
        ])
        if (pts.length < 2) return null
        return (
          <CartPath
            key={mp.mission_id}
            points={pts}
            color={cartPathColor(mp.cart_id)}
            dashed={mp.status === 'PENDING'}
          />
        )
      })}
    </>
  )
})

// ── 로봇 레이어: 위치/상태만 실시간 갱신 ───────────────────────────────────────
const RobotsLayer = memo(function RobotsLayer({ robots, selectedIds, onToggle }: {
  robots: Map<number, RobotData>; selectedIds: Set<number>; onToggle: (id: number) => void
}) {
  return (
    <>
      {Array.from(robots.values()).map((robot) => (
        <DynamicRobot
          key={robot.id}
          data={robot}
          selected={selectedIds.has(robot.id)}
          onToggle={() => onToggle(robot.id)}
        />
      ))}
    </>
  )
})

// ─────────────────────────────────────────────────────────────────────────────
// API 미응답 시 빈 폴백 (로딩 전 표시)
// ─────────────────────────────────────────────────────────────────────────────
const FALLBACK_CARTS: CartsData = {
  summary: { total: 0, idle: 0, moving: 0, working: 0, charging: 0, error: 0, avg_battery: 0 },
  carts: [],
}

const FALLBACK_MISSIONS: MissionsData = {
  total: 0, pending: 0, in_progress: 0, completed: 0, failed: 0, aborted: 0,
  success_rate: 0, avg_duration_sec: 0, pickup_failures: 0, path_blocked_events: 0, human_assist_pending: 0,
}

const FALLBACK_ORDERS: OrdersData = {
  total: 0, pending: 0, processing: 0, fulfilled: 0, cancelled: 0,
  fulfillment_rate: 0, avg_wait_time_sec: 0, avg_fulfillment_time_sec: 0,
  orders: [],
}

// ─────────────────────────────────────────────────────────────────────────────
// 범례 색상
// ─────────────────────────────────────────────────────────────────────────────
const STATE_LEGEND = [
  { cls: 'text-blue-400',    label: '대기'  },
  { cls: 'text-emerald-400', label: '이동'  },
  { cls: 'text-amber-400',   label: '회피'  },
  { cls: 'text-purple-400',  label: '작업'  },
  { cls: 'text-cyan-400',    label: '충전'  },
  { cls: 'text-red-400',     label: '오류'  },
]

// ─────────────────────────────────────────────────────────────────────────────
// 아이콘 (SVG) — 이모지 없이
// ─────────────────────────────────────────────────────────────────────────────
function HamburgerIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
      <rect x="2" y="4"  width="14" height="1.8" rx="0.9" fill="currentColor" />
      <rect x="2" y="8.1" width="14" height="1.8" rx="0.9" fill="currentColor" />
      <rect x="2" y="12.2" width="14" height="1.8" rx="0.9" fill="currentColor" />
    </svg>
  )
}

function BellIcon({ hasCrit }: { hasCrit: boolean }) {
  return (
    <span className="relative inline-flex">
      <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
        <path d="M9 2a5 5 0 0 0-5 5v3l-1.5 2h13L14 10V7a5 5 0 0 0-5-5z" stroke="currentColor" strokeWidth="1.4" fill="none" />
        <path d="M7.5 14.5a1.5 1.5 0 0 0 3 0" stroke="currentColor" strokeWidth="1.4" />
      </svg>
      {hasCrit && (
        <span className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-red-500 border border-slate-900" />
      )}
    </span>
  )
}

function CloseIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
      <path d="M3 3l10 10M13 3L3 13" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  )
}

function MicIcon({ hasLogs }: { hasLogs: boolean }) {
  return (
    <span className="relative inline-flex">
      <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
        <rect x="7" y="2" width="4" height="9" rx="2" stroke="currentColor" strokeWidth="1.4" />
        <path d="M4.5 9a4.5 4.5 0 0 0 9 0" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        <path d="M9 14.5v2" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
      </svg>
      {hasLogs && (
        <span className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-teal-500 border border-slate-900" />
      )}
    </span>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// 사이드 드로어
// ─────────────────────────────────────────────────────────────────────────────
function Drawer({
  open, side, width, title, onClose, children,
}: {
  open: boolean; side: 'left' | 'right'; width: number; title: string
  onClose: () => void; children: React.ReactNode
}) {
  const translate = side === 'left'
    ? (open ? 'translate-x-0' : '-translate-x-full')
    : (open ? 'translate-x-0' : 'translate-x-full')
  const border = side === 'left' ? 'border-r' : 'border-l'

  return (
    <>
      {open && (
        <div
          className="absolute inset-0 z-20 bg-black/40 backdrop-blur-[1px]"
          onClick={onClose}
        />
      )}
      <div
        className={`absolute top-0 ${side}-0 h-full z-30 flex flex-col
                    bg-slate-900/95 backdrop-blur-md ${border} border-white/[0.08]
                    transition-transform duration-300 ease-out`}
        style={{ width, transform: open ? 'translateX(0)' : `translateX(${side === 'left' ? '-100%' : '100%'})` }}
      >
        {/* Drawer header */}
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-white/[0.06] flex-shrink-0">
          <span className="text-sm font-bold text-white">{title}</span>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-white transition-colors"
          >
            <CloseIcon />
          </button>
        </div>
        {/* Scrollable content */}
        <div className="flex-1 overflow-y-auto p-5 flex flex-col gap-5">
          {children}
        </div>
      </div>
    </>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// 메인 컴포넌트
// ─────────────────────────────────────────────────────────────────────────────
export default function FMSDashboard() {
  const [leftOpen,    setLeftOpen]    = useState(false)
  const [rightOpen,   setRightOpen]   = useState(false)
  const [alertOpen,   setAlertOpen]   = useState(false)
  const [voiceOpen,   setVoiceOpen]   = useState(false)
  const [simEnabled,  setSimEnabled]  = useState(false)
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set())

  const WS_URL = process.env.NEXT_PUBLIC_FMS_WS_URL
  const { robots: wsRobots, connected } = useRobotWebSocket(WS_URL)
  const { robots: simRobots }           = useDemoSimulation(simEnabled)
  const voiceLogs                       = useVoiceLogs()
  const activePaths                     = useActivePaths(3000)
  const {
    carts: apiCarts, missions: apiMissions, orders: apiOrders,
    events: apiEvents, alerts: apiAlerts, sessions: apiSessions,
  } = useDashboardData(5000)

  // SIM 모드 시 시뮬레이션 데이터, 아닐 때 WebSocket(또는 기본) 데이터
  const robots = simEnabled ? simRobots : wsRobots

  const toggleRobot = useCallback((id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }, [])

  const critCount = apiAlerts.filter((a) => a.severity === 'CRITICAL').length

  return (
    <div className="relative w-screen h-screen overflow-hidden bg-slate-950">

      {/* ── 3D Canvas ── */}
      <Canvas
        orthographic shadows dpr={[1, 2]}
        camera={{ position: [80, 100, 80], zoom: 6, near: 0.1, far: 5000 }}
        style={{ position: 'absolute', inset: 0 }}
        onCreated={({ camera }) => {
          camera.lookAt(0, 0, 0)
          if (camera instanceof THREE.OrthographicCamera) {
            camera.zoom = 6
            camera.updateProjectionMatrix()
          }
        }}
      >
        <MapControls
          enableRotate={false} enableDamping dampingFactor={0.05}
          target={[0, 0, 0]} minZoom={3} maxZoom={300}
        />
        <StaticScene />
        <PathsLayer activePaths={activePaths} />
        <RobotsLayer robots={robots} selectedIds={selectedIds} onToggle={toggleRobot} />
      </Canvas>

      {/* ── 헤더 ── */}
      <header className="absolute top-0 left-0 right-0 z-10 flex items-center justify-between
                         px-4 py-2.5 bg-slate-900/90 backdrop-blur-sm border-b border-white/[0.06]">
        {/* 좌측: 좌측 햄버거 */}
        <div className="flex items-center gap-3">
          <button
            onClick={() => { setLeftOpen(!leftOpen); setRightOpen(false); setAlertOpen(false) }}
            className={`p-2 rounded-lg transition-colors ${leftOpen ? 'bg-slate-700 text-white' : 'text-slate-400 hover:text-white hover:bg-slate-800'}`}
            title="세션 기록"
          >
            <HamburgerIcon />
          </button>

          <div>
            <h1 className="text-sm font-bold text-white leading-none">FMS 관제 대시보드</h1>
            <p className="text-[11px] text-slate-400 mt-0.5">
              로봇 {apiCarts?.summary.total ?? robots.size}기 · 선반 256개 · 로봇 클릭 → 상태 토글
            </p>
          </div>

          {(() => {
            const hasActiveSession = apiSessions.some((s) => s.status === 'RUNNING')
            const isLive = WS_URL && connected && hasActiveSession
            const label = !WS_URL
              ? '● DEMO'
              : !connected
                ? '○ 재연결'
                : !hasActiveSession
                  ? '○ 대기 중'
                  : '● LIVE'
            const cls = !WS_URL
              ? 'border-slate-600 text-slate-500 bg-slate-900/60'
              : !connected
                ? 'border-red-500 text-red-400 bg-red-950/60'
                : !hasActiveSession
                  ? 'border-slate-500 text-slate-400 bg-slate-800/60'
                  : 'border-emerald-500 text-emerald-400 bg-emerald-950/60'
            return (
              <span className={`text-xs px-2 py-0.5 rounded-full border ${cls}`}>
                {label}
              </span>
            )
          })()}

          {/* SIM 토글 */}
          <button
            onClick={() => setSimEnabled((v) => !v)}
            className={`text-xs px-3 py-1 rounded-full border font-semibold transition-colors ${
              simEnabled
                ? 'border-violet-500 text-violet-300 bg-violet-950/70'
                : 'border-slate-600 text-slate-500 bg-slate-900/60 hover:border-slate-500 hover:text-slate-300'
            }`}
            title="브라우저 내 이동 시뮬레이션 ON/OFF"
          >
            {simEnabled ? '■ SIM 중지' : '▷ SIM 시작'}
          </button>
        </div>

        {/* 중앙: 로봇 상태 범례 */}
        <div className="hidden md:flex items-center gap-4 text-xs">
          {STATE_LEGEND.map(({ cls, label }) => (
            <span key={label} className={`${cls} font-medium`}>● {label}</span>
          ))}
        </div>

        {/* 우측: 음성로그 + 알림 + 우측 햄버거 */}
        <div className="flex items-center gap-2">
          {/* 음성 로그 */}
          <div className="relative">
            <button
              onClick={() => { setVoiceOpen(!voiceOpen); setAlertOpen(false); setLeftOpen(false); setRightOpen(false) }}
              className={`p-2 rounded-lg transition-colors ${voiceOpen ? 'bg-slate-700 text-white' : 'text-slate-400 hover:text-white hover:bg-slate-800'}`}
              title="음성 로그"
            >
              <MicIcon hasLogs={voiceLogs.length > 0} />
            </button>

            {voiceOpen && (
              <div
                className="absolute top-full right-0 mt-2 z-40
                           bg-slate-900/98 backdrop-blur-md border border-white/[0.08]
                           rounded-2xl shadow-2xl shadow-black/60 overflow-hidden"
                style={{ width: 'calc(48vw)', maxHeight: 'calc(85vh)' }}
                onClick={(e) => e.stopPropagation()}
              >
                <div className="p-5 h-full">
                  <VoiceLogPanel
                    logs={voiceLogs}
                    maxRows={20}
                    onTTS={async (text) => {
                      const api = process.env.NEXT_PUBLIC_FMS_API_URL ?? ''
                      const res = await fetch(`${api}/api/tts`, {
                        method:  'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body:    JSON.stringify({ text }),
                      })
                      if (!res.ok) throw new Error(`TTS 전송 실패: ${res.status}`)
                    }}
                  />
                </div>
              </div>
            )}
          </div>

          {/* 알림 */}
          <div className="relative">
            <button
              onClick={() => { setAlertOpen(!alertOpen); setVoiceOpen(false); setLeftOpen(false); setRightOpen(false) }}
              className={`p-2 rounded-lg transition-colors ${alertOpen ? 'bg-slate-700 text-white' : 'text-slate-400 hover:text-white hover:bg-slate-800'}`}
              title="알림"
            >
              <BellIcon hasCrit={critCount > 0} />
            </button>

            {/* 알림 드롭다운 */}
            {alertOpen && (
              <div
                className="absolute top-full right-0 mt-2 w-96 z-40
                           bg-slate-900/98 backdrop-blur-md border border-white/[0.08]
                           rounded-2xl shadow-2xl shadow-black/60 overflow-hidden"
                onClick={(e) => e.stopPropagation()}
              >
                <div className="p-4">
                  <AlertPanel alerts={apiAlerts} maxRows={6} />
                </div>
              </div>
            )}
          </div>

          <button
            onClick={() => { setRightOpen(!rightOpen); setLeftOpen(false); setAlertOpen(false) }}
            className={`p-2 rounded-lg transition-colors ${rightOpen ? 'bg-slate-700 text-white' : 'text-slate-400 hover:text-white hover:bg-slate-800'}`}
            title="대시보드 패널"
          >
            <HamburgerIcon />
          </button>
        </div>
      </header>

      {/* ── 좌측 드로어: 세션 기록 ── */}
      <Drawer open={leftOpen} side="left" width={520} title="세션 기록" onClose={() => setLeftOpen(false)}>
        <SessionList
          sessions={apiSessions}
          className="flex-1"
        />
      </Drawer>

      {/* ── 우측 드로어: 집계 패널 ── */}
      <Drawer open={rightOpen} side="right" width={620} title="통계 대시보드" onClose={() => setRightOpen(false)}>
        {/* 1. 로봇 현황 */}
        <div className="flex-shrink-0" style={{ height: 340 }}>
          <CartFleetCard data={apiCarts ?? FALLBACK_CARTS} className="h-full" />
        </div>

        {/* 2. 미션 이벤트 */}
        <div className="flex-shrink-0" style={{ height: 280 }}>
          <MissionFeed events={apiEvents} maxRows={6} className="h-full" />
        </div>

        {/* 3. 미션 현황 */}
        <div className="flex-shrink-0" style={{ height: 280 }}>
          <MissionsCard data={apiMissions ?? FALLBACK_MISSIONS} className="h-full" />
        </div>

        {/* 4. 주문 현황 */}
        <div className="flex-shrink-0" style={{ height: 360 }}>
          <OrdersCard data={apiOrders ?? FALLBACK_ORDERS} className="h-full" />
        </div>
      </Drawer>

      {/* ── 하단 조작 안내 ── */}
      <div className="absolute bottom-4 right-5 z-10 text-xs text-slate-600 select-none pointer-events-none">
        스크롤: 줌 &nbsp;|&nbsp; 우클릭+드래그: 이동 &nbsp;|&nbsp; 로봇 클릭: 상태 토글
      </div>
    </div>
  )
}
