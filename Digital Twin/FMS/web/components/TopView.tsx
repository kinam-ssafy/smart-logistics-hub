'use client'

import { useMemo, useRef, useCallback } from 'react'
import { Canvas, useThree } from '@react-three/fiber'
import { MapControls, Text, Line } from '@react-three/drei'
import * as THREE from 'three'
import Link from 'next/link'

// ─────────────────────────────────────────────────────────────────────────────
// 좌표계
// display_x = -source_x (FMSDashboard WAREHOUSE_SHELVES 기준, x축 반전)
// display_z = source_z - 2 (SHELF_Z_OFFSET = -2)
// ─────────────────────────────────────────────────────────────────────────────

const CAT_COLORS: Record<string, string> = {
  A: '#EF4444', B: '#F97316', C: '#EAB308',
  D: '#22C55E', E: '#3B82F6', F: '#8B5CF6', G: '#EC4899',
}

const CAT_LABELS: Record<string, string> = {
  A: 'A구역', B: 'B구역', C: 'C구역', D: 'D구역',
  E: 'E구역', F: 'F구역', G: 'G구역',
}

// 선반 256개 — (render_x, render_z, category)
const SHELVES: Array<{ x: number; z: number; cat: string }> = [
  // ── A (빨강) ──────────────────────────────────────────────────────────────
  { x:  -5, z: -36.125, cat:'A' }, { x: -14, z: -36.125, cat:'A' },
  { x: -23, z: -36.125, cat:'A' }, { x: -32, z: -36.125, cat:'A' },
  { x: -46, z: -36.125, cat:'A' }, { x: -55, z: -36.125, cat:'A' },
  { x: -64, z: -36.125, cat:'A' }, { x: -73, z: -36.125, cat:'A' },
  { x:  -5, z: -32.125, cat:'A' }, { x: -14, z: -32.125, cat:'A' },
  { x: -23, z: -32.125, cat:'A' }, { x: -32, z: -32.125, cat:'A' },
  { x: -46, z: -32.125, cat:'A' }, { x: -55, z: -32.125, cat:'A' },
  { x: -64, z: -32.125, cat:'A' }, { x: -73, z: -32.125, cat:'A' },
  { x:  -5, z: -28.125, cat:'A' }, { x: -14, z: -28.125, cat:'A' },
  { x: -23, z: -28.125, cat:'A' }, { x: -32, z: -28.125, cat:'A' },
  { x: -46, z: -28.125, cat:'A' }, { x: -55, z: -28.125, cat:'A' },
  { x: -64, z: -28.125, cat:'A' }, { x: -73, z: -28.125, cat:'A' },
  { x:  -5, z: -24.125, cat:'A' }, { x: -14, z: -24.125, cat:'A' },
  { x: -23, z: -24.125, cat:'A' }, { x: -32, z: -24.125, cat:'A' },
  { x: -46, z: -24.125, cat:'A' }, { x: -55, z: -24.125, cat:'A' },
  { x: -64, z: -24.125, cat:'A' }, { x: -73, z: -24.125, cat:'A' },
  { x: -46, z: -15.625, cat:'A' }, { x: -55, z: -15.625, cat:'A' },
  { x: -64, z: -15.625, cat:'A' }, { x: -73, z: -15.625, cat:'A' },
  { x:  -5, z: -15.375, cat:'A' }, { x: -14, z: -15.375, cat:'A' },
  { x: -23, z: -15.375, cat:'A' }, { x: -32, z: -15.375, cat:'A' },
  { x: -46, z: -11.625, cat:'A' }, { x: -55, z: -11.625, cat:'A' },
  { x: -64, z: -11.625, cat:'A' }, { x: -73, z: -11.625, cat:'A' },
  { x:  -5, z: -11.375, cat:'A' }, { x: -14, z: -11.375, cat:'A' },
  { x: -23, z: -11.375, cat:'A' }, { x: -32, z: -11.375, cat:'A' },
  { x: -46, z:  -7.625, cat:'A' }, { x: -55, z:  -7.625, cat:'A' },
  { x: -64, z:  -7.625, cat:'A' }, { x: -73, z:  -7.625, cat:'A' },
  { x:  -5, z:  -7.375, cat:'A' }, { x: -14, z:  -7.375, cat:'A' },
  { x: -23, z:  -7.375, cat:'A' }, { x: -32, z:  -7.375, cat:'A' },
  { x: -46, z:  -3.625, cat:'A' }, { x: -55, z:  -3.625, cat:'A' },
  { x: -64, z:  -3.625, cat:'A' }, { x: -73, z:  -3.625, cat:'A' },
  { x:  -5, z:  -3.375, cat:'A' }, { x: -14, z:  -3.375, cat:'A' },
  { x: -23, z:  -3.375, cat:'A' }, { x: -32, z:  -3.375, cat:'A' },
  // ── B (주황) ──────────────────────────────────────────────────────────────
  { x:  73, z: -36.125, cat:'B' }, { x:  64, z: -36.125, cat:'B' },
  { x:  55, z: -36.125, cat:'B' }, { x:  46, z: -36.125, cat:'B' },
  { x:  32, z: -36.125, cat:'B' }, { x:  23, z: -36.125, cat:'B' },
  { x:  14, z: -36.125, cat:'B' }, { x:   5, z: -36.125, cat:'B' },
  { x:  73, z: -32.125, cat:'B' }, { x:  64, z: -32.125, cat:'B' },
  { x:  55, z: -32.125, cat:'B' }, { x:  46, z: -32.125, cat:'B' },
  { x:  32, z: -32.125, cat:'B' }, { x:  23, z: -32.125, cat:'B' },
  { x:  14, z: -32.125, cat:'B' }, { x:   5, z: -32.125, cat:'B' },
  { x:  73, z: -28.125, cat:'B' }, { x:  64, z: -28.125, cat:'B' },
  { x:  55, z: -28.125, cat:'B' }, { x:  46, z: -28.125, cat:'B' },
  { x:  32, z: -28.125, cat:'B' }, { x:  23, z: -28.125, cat:'B' },
  { x:  14, z: -28.125, cat:'B' }, { x:   5, z: -28.125, cat:'B' },
  { x:  73, z: -24.125, cat:'B' }, { x:  64, z: -24.125, cat:'B' },
  { x:  55, z: -24.125, cat:'B' }, { x:  46, z: -24.125, cat:'B' },
  { x:  32, z: -24.125, cat:'B' }, { x:  23, z: -24.125, cat:'B' },
  { x:  14, z: -24.125, cat:'B' }, { x:   5, z: -24.125, cat:'B' },
  { x:  32, z: -15.625, cat:'B' }, { x:  23, z: -15.625, cat:'B' },
  { x:  14, z: -15.625, cat:'B' }, { x:   5, z: -15.625, cat:'B' },
  { x:  32, z: -11.625, cat:'B' }, { x:  23, z: -11.625, cat:'B' },
  { x:  14, z: -11.625, cat:'B' }, { x:   5, z: -11.625, cat:'B' },
  { x:  32, z:  -7.625, cat:'B' }, { x:  23, z:  -7.625, cat:'B' },
  { x:  14, z:  -7.625, cat:'B' }, { x:   5, z:  -7.625, cat:'B' },
  { x:  32, z:  -3.625, cat:'B' }, { x:  23, z:  -3.625, cat:'B' },
  { x:  14, z:  -3.625, cat:'B' }, { x:   5, z:  -3.625, cat:'B' },
  // ── C (노랑) ──────────────────────────────────────────────────────────────
  { x: -46, z:   1.375, cat:'C' }, { x: -55, z:   1.375, cat:'C' },
  { x: -64, z:   1.375, cat:'C' }, { x: -73, z:   1.375, cat:'C' },
  { x: -46, z:   5.375, cat:'C' }, { x: -55, z:   5.375, cat:'C' },
  { x: -64, z:   5.375, cat:'C' }, { x: -73, z:   5.375, cat:'C' },
  { x: -46, z:   9.375, cat:'C' }, { x: -55, z:   9.375, cat:'C' },
  { x: -64, z:   9.375, cat:'C' }, { x: -73, z:   9.375, cat:'C' },
  { x: -46, z:  13.375, cat:'C' }, { x: -55, z:  13.375, cat:'C' },
  { x: -64, z:  13.375, cat:'C' }, { x: -73, z:  13.375, cat:'C' },
  { x: -46, z:  21.875, cat:'C' }, { x: -55, z:  21.875, cat:'C' },
  { x: -64, z:  21.875, cat:'C' }, { x: -73, z:  21.875, cat:'C' },
  { x: -46, z:  25.875, cat:'C' }, { x: -55, z:  25.875, cat:'C' },
  { x: -64, z:  25.875, cat:'C' }, { x: -73, z:  25.875, cat:'C' },
  { x: -46, z:  29.875, cat:'C' }, { x: -55, z:  29.875, cat:'C' },
  { x: -64, z:  29.875, cat:'C' }, { x: -73, z:  29.875, cat:'C' },
  { x: -46, z:  33.875, cat:'C' }, { x: -55, z:  33.875, cat:'C' },
  { x: -64, z:  33.875, cat:'C' }, { x: -73, z:  33.875, cat:'C' },
  // ── D (초록) ──────────────────────────────────────────────────────────────
  { x:  -5, z:   1.375, cat:'D' }, { x: -14, z:   1.375, cat:'D' },
  { x: -23, z:   1.375, cat:'D' }, { x: -32, z:   1.375, cat:'D' },
  { x:  -5, z:   5.375, cat:'D' }, { x: -14, z:   5.375, cat:'D' },
  { x: -23, z:   5.375, cat:'D' }, { x: -32, z:   5.375, cat:'D' },
  { x:  -5, z:   9.375, cat:'D' }, { x: -14, z:   9.375, cat:'D' },
  { x: -23, z:   9.375, cat:'D' }, { x: -32, z:   9.375, cat:'D' },
  { x:  -5, z:  13.375, cat:'D' }, { x: -14, z:  13.375, cat:'D' },
  { x: -23, z:  13.375, cat:'D' }, { x: -32, z:  13.375, cat:'D' },
  { x:  -5, z:  22.125, cat:'D' }, { x: -14, z:  22.125, cat:'D' },
  { x: -23, z:  22.125, cat:'D' }, { x: -32, z:  22.125, cat:'D' },
  { x:  -5, z:  26.125, cat:'D' }, { x: -14, z:  26.125, cat:'D' },
  { x: -23, z:  26.125, cat:'D' }, { x: -32, z:  26.125, cat:'D' },
  { x:  -5, z:  30.125, cat:'D' }, { x: -14, z:  30.125, cat:'D' },
  { x: -23, z:  30.125, cat:'D' }, { x: -32, z:  30.125, cat:'D' },
  { x:  -5, z:  34.125, cat:'D' }, { x: -14, z:  34.125, cat:'D' },
  { x: -23, z:  34.125, cat:'D' }, { x: -32, z:  34.125, cat:'D' },
  // ── E (파랑) ──────────────────────────────────────────────────────────────
  { x:  31.75, z:   1.375, cat:'E' }, { x:  22.75, z:   1.375, cat:'E' },
  { x:  13.75, z:   1.375, cat:'E' }, { x:   4.75, z:   1.375, cat:'E' },
  { x:  31.75, z:   5.375, cat:'E' }, { x:  22.75, z:   5.375, cat:'E' },
  { x:  13.75, z:   5.375, cat:'E' }, { x:   4.75, z:   5.375, cat:'E' },
  { x:  31.75, z:   9.375, cat:'E' }, { x:  22.75, z:   9.375, cat:'E' },
  { x:  13.75, z:   9.375, cat:'E' }, { x:   4.75, z:   9.375, cat:'E' },
  { x:  31.75, z:  13.375, cat:'E' }, { x:  22.75, z:  13.375, cat:'E' },
  { x:  13.75, z:  13.375, cat:'E' }, { x:   4.75, z:  13.375, cat:'E' },
  { x:  31.75, z:  21.875, cat:'E' }, { x:  22.75, z:  21.875, cat:'E' },
  { x:  13.75, z:  21.875, cat:'E' }, { x:   4.75, z:  21.875, cat:'E' },
  { x:  31.75, z:  25.875, cat:'E' }, { x:  22.75, z:  25.875, cat:'E' },
  { x:  13.75, z:  25.875, cat:'E' }, { x:   4.75, z:  25.875, cat:'E' },
  { x:  31.75, z:  29.875, cat:'E' }, { x:  22.75, z:  29.875, cat:'E' },
  { x:  13.75, z:  29.875, cat:'E' }, { x:   4.75, z:  29.875, cat:'E' },
  { x:  31.75, z:  33.875, cat:'E' }, { x:  22.75, z:  33.875, cat:'E' },
  { x:  13.75, z:  33.875, cat:'E' }, { x:   4.75, z:  33.875, cat:'E' },
  // ── F (보라) ──────────────────────────────────────────────────────────────
  { x:  72.75, z:   1.375, cat:'F' }, { x:  63.75, z:   1.375, cat:'F' },
  { x:  54.75, z:   1.375, cat:'F' }, { x:  45.75, z:   1.375, cat:'F' },
  { x:  72.75, z:   5.375, cat:'F' }, { x:  63.75, z:   5.375, cat:'F' },
  { x:  54.75, z:   5.375, cat:'F' }, { x:  45.75, z:   5.375, cat:'F' },
  { x:  72.75, z:   9.375, cat:'F' }, { x:  63.75, z:   9.375, cat:'F' },
  { x:  54.75, z:   9.375, cat:'F' }, { x:  45.75, z:   9.375, cat:'F' },
  { x:  72.75, z:  13.375, cat:'F' }, { x:  63.75, z:  13.375, cat:'F' },
  { x:  54.75, z:  13.375, cat:'F' }, { x:  45.75, z:  13.375, cat:'F' },
  { x:  72.75, z:  22.125, cat:'F' }, { x:  63.75, z:  22.125, cat:'F' },
  { x:  54.75, z:  22.125, cat:'F' }, { x:  45.75, z:  22.125, cat:'F' },
  { x:  72.75, z:  26.125, cat:'F' }, { x:  63.75, z:  26.125, cat:'F' },
  { x:  54.75, z:  26.125, cat:'F' }, { x:  45.75, z:  26.125, cat:'F' },
  { x:  72.75, z:  30.125, cat:'F' }, { x:  63.75, z:  30.125, cat:'F' },
  { x:  54.75, z:  30.125, cat:'F' }, { x:  45.75, z:  30.125, cat:'F' },
  { x:  72.75, z:  34.125, cat:'F' }, { x:  63.75, z:  34.125, cat:'F' },
  { x:  54.75, z:  34.125, cat:'F' }, { x:  45.75, z:  34.125, cat:'F' },
  // ── G (분홍) ──────────────────────────────────────────────────────────────
  { x:  73, z: -15.375, cat:'G' }, { x:  64, z: -15.375, cat:'G' },
  { x:  55, z: -15.375, cat:'G' }, { x:  46, z: -15.375, cat:'G' },
  { x:  73, z: -11.375, cat:'G' }, { x:  64, z: -11.375, cat:'G' },
  { x:  55, z: -11.375, cat:'G' }, { x:  46, z: -11.375, cat:'G' },
  { x:  73, z:  -7.375, cat:'G' }, { x:  64, z:  -7.375, cat:'G' },
  { x:  55, z:  -7.375, cat:'G' }, { x:  46, z:  -7.375, cat:'G' },
  { x:  73, z:  -3.375, cat:'G' }, { x:  64, z:  -3.375, cat:'G' },
  { x:  55, z:  -3.375, cat:'G' }, { x:  46, z:  -3.375, cat:'G' },
]

// ─────────────────────────────────────────────────────────────────────────────
// 구역 정의 (FMSDashboard.tsx ZONE_OFFSET_X=63.0, ZONE_OFFSET_Z=108.471 적용 값)
// ─────────────────────────────────────────────────────────────────────────────
const ZONE_CHARGING  = { cx:  62.01, cz:  65.72, w: 40, d: 24, color: '#0891B2', label: '충전 구역' }
const ZONE_EXPORT    = { cx:  89.24, cz: -40.02, w: 10, d: 24, color: '#059669', label: '반출 구역' }
const ZONES_ERROR = [
  { cx: -39.40, cz: -20.66, w: 6, d: 6, color: '#DC2626', label: '오류' },
  { cx:  38.60, cz: -20.66, w: 6, d: 6, color: '#DC2626', label: '' },
  { cx: -39.40, cz:  16.84, w: 6, d: 6, color: '#DC2626', label: '' },
  { cx:  38.35, cz:  16.84, w: 6, d: 6, color: '#DC2626', label: '' },
]
const ZONES_PICK = [
  { cx: -52.75, cz: -47.37, w: 14, d: 6 }, { cx: -72.75, cz: -47.37, w: 14, d: 6 },
  { cx: -91.20, cz: -41.62, w:  6, d:14 }, { cx: -91.20, cz: -27.62, w:  6, d:14 },
  { cx: -91.20, cz:  14.38, w:  6, d:14 }, { cx: -91.20, cz:  28.38, w:  6, d:14 },
  { cx: -91.20, cz:   0.38, w:  6, d:14 }, { cx: -91.20, cz: -13.62, w:  6, d:14 },
  { cx: -32.75, cz: -47.37, w: 14, d: 6 }, { cx: -12.75, cz: -47.37, w: 14, d: 6 },
  { cx:   7.25, cz: -47.37, w: 14, d: 6 }, { cx:  27.25, cz: -47.37, w: 14, d: 6 },
  { cx:  47.25, cz: -47.37, w: 14, d: 6 }, { cx:  67.25, cz: -47.37, w: 14, d: 6 },
]

// ─────────────────────────────────────────────────────────────────────────────
// 씬 컴포넌트
// ─────────────────────────────────────────────────────────────────────────────

function Floor() {
  return (
    <mesh rotation-x={-Math.PI / 2} position={[0, -0.02, 0]} receiveShadow>
      <planeGeometry args={[700, 700]} />
      <meshBasicMaterial color="#060C18" />
    </mesh>
  )
}

function GridLines() {
  const geo = useMemo(() => {
    const pts: THREE.Vector3[] = []
    const step = 10
    const ext  = 200
    for (let x = -ext; x <= ext; x += step) {
      pts.push(new THREE.Vector3(x, 0, -ext), new THREE.Vector3(x, 0, ext))
    }
    for (let z = -ext; z <= ext; z += step) {
      pts.push(new THREE.Vector3(-ext, 0, z), new THREE.Vector3(ext, 0, z))
    }
    return new THREE.BufferGeometry().setFromPoints(pts)
  }, [])
  return (
    <lineSegments geometry={geo} position={[0, 0.001, 0]}>
      <lineBasicMaterial color="#0E1E38" />
    </lineSegments>
  )
}

function FactoryFloor() {
  // 공장 본체 W=160, D=84 — 약간 밝은 배경
  return (
    <mesh rotation-x={-Math.PI / 2} position={[0, 0.003, 0]}>
      <planeGeometry args={[160, 84]} />
      <meshBasicMaterial color="#0A1628" />
    </mesh>
  )
}

// 사각형 테두리 (wireframe box 대신 LineLoop)
function RectOutline({ cx, cz, w, d, color, y = 0.05, lineWidth = 1 }: {
  cx: number; cz: number; w: number; d: number
  color: string; y?: number; lineWidth?: number
}) {
  const hw = w / 2, hd = d / 2
  const pts: [number, number, number][] = [
    [cx - hw, y, cz - hd],
    [cx + hw, y, cz - hd],
    [cx + hw, y, cz + hd],
    [cx - hw, y, cz + hd],
    [cx - hw, y, cz - hd],
  ]
  return <Line points={pts} color={color} lineWidth={lineWidth} />
}

// 구역 fills + 테두리 + 라벨
function ZoneRect({ cx, cz, w, d, color, label, opacity = 0.14, y = 0.01 }: {
  cx: number; cz: number; w: number; d: number
  color: string; label?: string; opacity?: number; y?: number
}) {
  return (
    <group>
      <mesh rotation-x={-Math.PI / 2} position={[cx, y, cz]}>
        <planeGeometry args={[w, d]} />
        <meshBasicMaterial color={color} transparent opacity={opacity} depthWrite={false} />
      </mesh>
      <RectOutline cx={cx} cz={cz} w={w} d={d} color={color} y={y + 0.005} lineWidth={1.5} />
      {label && (
        <Text
          position={[cx, y + 0.1, cz]}
          rotation-x={-Math.PI / 2}
          fontSize={3.2}
          color={color}
          anchorX="center"
          anchorY="middle"
          outlineWidth={0.3}
          outlineColor="#000000"
          fillOpacity={0.95}
        >
          {label}
        </Text>
      )}
    </group>
  )
}

// 피킹 스테이션 (라벨 없음, 얇은 amber 사각형)
function PickStations() {
  return (
    <>
      {ZONES_PICK.map((p, i) => (
        <ZoneRect key={i} cx={p.cx} cz={p.cz} w={p.w} d={p.d}
          color="#D97706" opacity={0.12}
          label={i === 0 ? '피킹 스테이션' : undefined}
          y={0.01}
        />
      ))}
    </>
  )
}

// 선반 — 카테고리별 InstancedMesh
function ShelvesLayer() {
  // 카테고리별로 그룹화
  const byCategory = useMemo(() => {
    const map: Record<string, typeof SHELVES> = {}
    for (const s of SHELVES) {
      if (!map[s.cat]) map[s.cat] = []
      map[s.cat].push(s)
    }
    return map
  }, [])

  const shelfGeo = useMemo(() => new THREE.BoxGeometry(6.8, 0.25, 2.0), [])

  return (
    <>
      {Object.entries(byCategory).map(([cat, items]) => {
        const color = CAT_COLORS[cat] ?? '#888'
        const mesh = new THREE.InstancedMesh(shelfGeo, new THREE.MeshBasicMaterial({ color }), items.length)
        const dummy = new THREE.Object3D()
        items.forEach((s, i) => {
          dummy.position.set(s.x, 0.14, s.z)
          dummy.updateMatrix()
          mesh.setMatrixAt(i, dummy.matrix)
        })
        mesh.instanceMatrix.needsUpdate = true
        return <primitive key={cat} object={mesh} />
      })}
    </>
  )
}

// 공장 외벽 경계 (OB: W=230, N=-65, S=90, L=-115, R=115)
function Boundaries() {
  return (
    <>
      {/* 내부 공장 건물 */}
      <RectOutline cx={0} cz={0} w={160} d={84} color="#334155" y={0.06} lineWidth={1.5} />
      {/* 외부 전체 구역 */}
      <RectOutline cx={0} cz={12.5} w={230} d={155} color="#1E3A5F" y={0.06} lineWidth={1} />
    </>
  )
}

// 중심 십자선
function CenterCross() {
  return (
    <>
      <Line points={[[-8, 0.08, 0], [8, 0.08, 0]]} color="#3B82F6" lineWidth={1.5} />
      <Line points={[[0, 0.08, -8], [0, 0.08, 8]]} color="#3B82F6" lineWidth={1.5} />
      <Text position={[0, 0.1, 0]} rotation-x={-Math.PI / 2}
        fontSize={2.5} color="#3B82F6" anchorX="center" anchorY="middle"
        outlineWidth={0.3} outlineColor="#000">
        0,0
      </Text>
    </>
  )
}

// 나침반 방향 표시 (씬 내부, 상단 -Z = 북쪽)
function Compass() {
  const dirs: Array<{ label: string; x: number; z: number }> = [
    { label: 'N', x:   0, z: -48 },
    { label: 'S', x:   0, z:  96 },
    { label: 'W', x: -88, z:   0 },
    { label: 'E', x:  88, z:   0 },
  ]
  return (
    <>
      {dirs.map(({ label, x, z }) => (
        <Text key={label} position={[x, 0.1, z]} rotation-x={-Math.PI / 2}
          fontSize={4} color="#475569" anchorX="center" anchorY="middle"
          outlineWidth={0.5} outlineColor="#000">
          {label}
        </Text>
      ))}
    </>
  )
}

// 전체 씬
function Scene() {
  return (
    <>
      <Floor />
      <GridLines />
      <FactoryFloor />
      <Compass />
      <Boundaries />

      {/* 충전 구역 */}
      <ZoneRect {...ZONE_CHARGING} opacity={0.18} />
      {/* 반출 구역 */}
      <ZoneRect {...ZONE_EXPORT} opacity={0.18} />
      {/* 오류 구역 */}
      {ZONES_ERROR.map((z, i) => <ZoneRect key={i} {...z} opacity={0.16} />)}
      {/* 피킹 스테이션 */}
      <PickStations />

      {/* 선반 (InstancedMesh) */}
      <ShelvesLayer />

      <CenterCross />
    </>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// HUD
// ─────────────────────────────────────────────────────────────────────────────
const ZONE_LEGEND = [
  { color: '#0891B2', label: '충전 구역' },
  { color: '#D97706', label: '피킹 스테이션' },
  { color: '#059669', label: '반출 구역' },
  { color: '#DC2626', label: '오류 처리 구역' },
]

function HUD() {
  return (
    <>
      {/* 상단 좌측 — 타이틀 */}
      <div className="absolute top-4 left-4 z-10">
        <div className="bg-slate-900/85 backdrop-blur border border-slate-700/60 rounded-xl px-4 py-3 shadow-2xl">
          <div className="flex items-center gap-2.5 mb-1">
            <span className="w-2 h-2 rounded-full bg-sky-400 animate-pulse" />
            <span className="text-[10px] font-mono tracking-[0.2em] text-sky-400 uppercase">Top View</span>
          </div>
          <h1 className="text-sm font-bold text-white leading-none">창고 레이아웃</h1>
          <p className="text-[11px] text-slate-400 mt-0.5">선반 256개 · 격자 10m</p>
        </div>
      </div>

      {/* 상단 우측 — 조작 안내 */}
      <div className="absolute top-4 right-4 z-10">
        <div className="bg-slate-900/75 backdrop-blur border border-slate-700/50 rounded-xl px-3 py-2.5 text-[11px] text-slate-400 space-y-1">
          <div className="flex items-center gap-2">
            <span className="text-slate-500">드래그</span><span className="text-slate-300">이동</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-slate-500">휠</span><span className="text-slate-300">확대/축소</span>
          </div>
          <div className="mt-1.5 pt-1.5 border-t border-slate-700/50">
            <Link href="/" className="text-sky-400 hover:text-sky-300 transition-colors">
              ← 대시보드
            </Link>
          </div>
        </div>
      </div>

      {/* 하단 좌측 — 구역 범례 */}
      <div className="absolute bottom-4 left-4 z-10">
        <div className="bg-slate-900/85 backdrop-blur border border-slate-700/60 rounded-xl px-3.5 py-3 shadow-xl">
          <p className="text-[10px] font-mono text-slate-500 uppercase tracking-wider mb-2">구역</p>
          <div className="space-y-1.5">
            {ZONE_LEGEND.map(({ color, label }) => (
              <div key={label} className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-sm flex-shrink-0 opacity-70"
                  style={{ backgroundColor: color, boxShadow: `0 0 6px ${color}66` }} />
                <span className="text-[11px] text-slate-300">{label}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* 하단 우측 — 선반 카테고리 범례 */}
      <div className="absolute bottom-4 right-4 z-10">
        <div className="bg-slate-900/85 backdrop-blur border border-slate-700/60 rounded-xl px-3.5 py-3 shadow-xl">
          <p className="text-[10px] font-mono text-slate-500 uppercase tracking-wider mb-2">선반 카테고리</p>
          <div className="grid grid-cols-2 gap-x-4 gap-y-1.5">
            {Object.entries(CAT_COLORS).map(([cat, color]) => (
              <div key={cat} className="flex items-center gap-2">
                <span className="w-3 h-3 rounded-sm flex-shrink-0"
                  style={{ backgroundColor: color, boxShadow: `0 0 5px ${color}88` }} />
                <span className="text-[11px] text-slate-300">{CAT_LABELS[cat]}</span>
              </div>
            ))}
          </div>
          <p className="text-[10px] text-slate-500 mt-2 pt-1.5 border-t border-slate-700/50">
            총 256개 선반
          </p>
        </div>
      </div>
    </>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// 메인
// ─────────────────────────────────────────────────────────────────────────────
export default function TopView() {
  return (
    <div className="relative w-screen h-screen overflow-hidden bg-[#060C18]">
      <Canvas
        orthographic
        camera={{
          position: [0, 300, 0.001],   // 거의 수직 탑뷰 (+0.001 짐벌락 방지)
          up: [0, 0, -1],              // 화면 위 = 북쪽 (−Z)
          zoom: 5,
          near: 1,
          far: 2000,
        }}
        dpr={[1, 2]}
        gl={{ antialias: true }}
        style={{ position: 'absolute', inset: 0 }}
      >
        <Scene />
        <MapControls
          enableRotate={false}
          enableDamping
          dampingFactor={0.08}
          screenSpacePanning={false}
          target={[0, 0, 0]}
          minZoom={2}
          maxZoom={80}
        />
      </Canvas>

      <HUD />
    </div>
  )
}
