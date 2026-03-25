'use client'

import { useMemo } from 'react'
import { Canvas } from '@react-three/fiber'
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
// 흰 배경용 구역 색상 (fill은 파스텔, border/label은 진한 색)
const ZONE_CHARGING  = { cx:  62.01, cz:  65.72, w: 40, d: 24, fill: '#BAE6FD', border: '#0284C7', label: '충전 구역' }
const ZONE_EXPORT    = { cx:  89.24, cz: -40.02, w: 10, d: 24, fill: '#BBF7D0', border: '#16A34A', label: '반출 구역' }
const ZONES_ERROR = [
  { cx: -39.40, cz: -20.66, w: 6, d: 6, fill: '#FECACA', border: '#DC2626', label: '오류' },
  { cx:  38.60, cz: -20.66, w: 6, d: 6, fill: '#FECACA', border: '#DC2626', label: '' },
  { cx: -39.40, cz:  16.84, w: 6, d: 6, fill: '#FECACA', border: '#DC2626', label: '' },
  { cx:  38.35, cz:  16.84, w: 6, d: 6, fill: '#FECACA', border: '#DC2626', label: '' },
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
// 씬 컴포넌트 — 흰 배경 + 조명/그림자 기반 3D 입체감
// ─────────────────────────────────────────────────────────────────────────────

// 외부 바닥 (흰색, 그림자 받기)
function Floor() {
  return (
    <mesh rotation-x={-Math.PI / 2} position={[0, -0.01, 0]} receiveShadow>
      <planeGeometry args={[800, 800]} />
      <meshStandardMaterial color="#F0F4F8" roughness={0.9} metalness={0} />
    </mesh>
  )
}

// 공장 내부 바닥 슬래브 (높이 0.15, 그림자 받기)
function FactoryFloor() {
  return (
    <mesh position={[0, 0.075, 0]} receiveShadow castShadow>
      <boxGeometry args={[160, 0.15, 84]} />
      <meshStandardMaterial color="#FFFFFF" roughness={0.85} metalness={0.02} />
    </mesh>
  )
}

// 10m 격자 (공장 바닥 위)
function GridLayer() {
  return (
    // eslint-disable-next-line @typescript-eslint/ban-ts-comment
    // @ts-ignore
    <gridHelper
      args={[400, 40, '#CBD5E1', '#E8EDF2']}
      position={[0, 0.16, 0]}
      rotation-y={0}
    />
  )
}

// 공장 외벽 (얇은 낮은 박스 4개, 그림자 캐스팅)
function FactoryWalls() {
  const mat = useMemo(
    () => new THREE.MeshStandardMaterial({ color: '#CBD5E1', roughness: 0.8, metalness: 0 }),
    [],
  )
  const H = 2.2, T = 0.5
  const walls: Array<[number, number, number, number, number, number]> = [
    // [px, py, pz, rx, ry, rz]  width×height×depth baked below
    [    0, H / 2 + 0.15, -42,  0, 0, 0],   // 북벽
    [    0, H / 2 + 0.15,  42,  0, 0, 0],   // 남벽
    [  -80, H / 2 + 0.15,   0,  0, Math.PI / 2, 0], // 서벽
    [   80, H / 2 + 0.15,   0,  0, Math.PI / 2, 0], // 동벽
  ]
  const sizes: [number, number, number][] = [
    [160, H, T], [160, H, T], [84 + T, H, T], [84 + T, H, T],
  ]
  return (
    <>
      {walls.map(([px, py, pz, rx, ry, rz], i) => (
        <mesh key={i} position={[px, py, pz]} rotation={[rx, ry, rz]} castShadow receiveShadow>
          <boxGeometry args={sizes[i]} />
          <primitive object={mat} attach="material" />
        </mesh>
      ))}
    </>
  )
}

// 구역 플랫폼 — 높이 있는 슬래브 + 상단 색칠 + 라벨
function ZonePlatform({ cx, cz, w, d, fill, border, label }: {
  cx: number; cz: number; w: number; d: number
  fill: string; border: string; label?: string
}) {
  const H = 0.35
  const hw = w / 2, hd = d / 2
  const outline: [number, number, number][] = [
    [cx - hw, H + 0.155, cz - hd],
    [cx + hw, H + 0.155, cz - hd],
    [cx + hw, H + 0.155, cz + hd],
    [cx - hw, H + 0.155, cz + hd],
    [cx - hw, H + 0.155, cz - hd],
  ]
  return (
    <group>
      {/* 슬래브 */}
      <mesh position={[cx, H / 2 + 0.15, cz]} castShadow receiveShadow>
        <boxGeometry args={[w, H, d]} />
        <meshStandardMaterial color={fill} roughness={0.75} metalness={0.05}
          transparent opacity={0.65} />
      </mesh>
      {/* 상단 테두리 라인 */}
      <Line points={outline} color={border} lineWidth={2} />
      {/* 라벨 */}
      {label && (
        <Text
          position={[cx, H + 0.16 + 0.12, cz]}
          rotation-x={-Math.PI / 2}
          fontSize={3.0}
          color={border}
          anchorX="center"
          anchorY="middle"
          outlineWidth={0.25}
          outlineColor="#FFFFFF"
        >
          {label}
        </Text>
      )}
    </group>
  )
}

// 피킹 스테이션
function PickStations() {
  return (
    <>
      {ZONES_PICK.map((p, i) => (
        <ZonePlatform key={i} cx={p.cx} cz={p.cz} w={p.w} d={p.d}
          fill="#FEF9C3" border="#CA8A04"
          label={i === 0 ? '피킹 스테이션' : undefined}
        />
      ))}
    </>
  )
}

// 선반 — 카테고리별 InstancedMesh (높이 3.2m, 그림자 캐스팅)
const SHELF_H = 3.2

function ShelvesLayer() {
  const meshes = useMemo(() => {
    const byCategory: Record<string, typeof SHELVES> = {}
    for (const s of SHELVES) {
      if (!byCategory[s.cat]) byCategory[s.cat] = []
      byCategory[s.cat].push(s)
    }
    const geo   = new THREE.BoxGeometry(6.8, SHELF_H, 2.0)
    const dummy = new THREE.Object3D()
    return Object.entries(byCategory).map(([cat, items]) => {
      const mat  = new THREE.MeshStandardMaterial({
        color:     CAT_COLORS[cat] ?? '#888',
        roughness: 0.55,
        metalness: 0.08,
      })
      const mesh = new THREE.InstancedMesh(geo, mat, items.length)
      mesh.castShadow    = true
      mesh.receiveShadow = true
      items.forEach((s, i) => {
        dummy.position.set(s.x, SHELF_H / 2 + 0.15, s.z)
        dummy.updateMatrix()
        mesh.setMatrixAt(i, dummy.matrix)
      })
      mesh.instanceMatrix.needsUpdate = true
      return { cat, mesh }
    })
  }, [])

  return (
    <>
      {meshes.map(({ cat, mesh }) => (
        <primitive key={cat} object={mesh} />
      ))}
    </>
  )
}

// 나침반
function Compass() {
  const dirs = [
    { label: 'N', x:   0, z: -50 },
    { label: 'S', x:   0, z:  98 },
    { label: 'W', x: -90, z:   0 },
    { label: 'E', x:  90, z:   0 },
  ]
  return (
    <>
      {dirs.map(({ label, x, z }) => (
        <Text key={label} position={[x, 0.2, z]} rotation-x={-Math.PI / 2}
          fontSize={4.5} color="#94A3B8" anchorX="center" anchorY="middle"
          outlineWidth={0.6} outlineColor="#FFFFFF">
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
      {/* 조명 — 주변광 + 사이드 방향광(그림자) */}
      <ambientLight intensity={1.1} />
      <directionalLight
        position={[90, 180, 60]}
        intensity={1.4}
        castShadow
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
        shadow-camera-left={-150}
        shadow-camera-right={150}
        shadow-camera-top={100}
        shadow-camera-bottom={-80}
        shadow-camera-near={1}
        shadow-camera-far={600}
        shadow-bias={-0.001}
      />
      {/* 약한 보조 역광 (선반 측면 채우기) */}
      <directionalLight position={[-60, 80, -40]} intensity={0.35} />

      <Floor />
      <FactoryFloor />
      <GridLayer />
      <FactoryWalls />
      <Compass />

      {/* 구역 플랫폼 */}
      <ZonePlatform {...ZONE_CHARGING} />
      <ZonePlatform {...ZONE_EXPORT} />
      {ZONES_ERROR.map((z, i) => <ZonePlatform key={i} {...z} />)}
      <PickStations />

      {/* 선반 */}
      <ShelvesLayer />
    </>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// HUD — 흰 배경 테마
// ─────────────────────────────────────────────────────────────────────────────
const ZONE_LEGEND = [
  { fill: '#BAE6FD', border: '#0284C7', label: '충전 구역' },
  { fill: '#FEF9C3', border: '#CA8A04', label: '피킹 스테이션' },
  { fill: '#BBF7D0', border: '#16A34A', label: '반출 구역' },
  { fill: '#FECACA', border: '#DC2626', label: '오류 처리 구역' },
]

function HUD() {
  return (
    <>
      {/* 상단 좌측 — 타이틀 */}
      <div className="absolute top-4 left-4 z-10">
        <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 shadow-lg">
          <div className="flex items-center gap-2 mb-1">
            <span className="w-2 h-2 rounded-full bg-blue-500" />
            <span className="text-[10px] font-semibold tracking-widest text-blue-500 uppercase">Top View</span>
          </div>
          <h1 className="text-sm font-bold text-slate-800 leading-none">창고 레이아웃</h1>
          <p className="text-[11px] text-slate-400 mt-0.5">선반 256개 · 격자 10m · 그림자 ON</p>
        </div>
      </div>

      {/* 상단 우측 — 조작 안내 */}
      <div className="absolute top-4 right-4 z-10">
        <div className="bg-white border border-slate-200 rounded-2xl px-3.5 py-2.5 shadow-lg text-[11px] space-y-1">
          <div className="flex items-center gap-2.5">
            <span className="text-slate-400 w-10">드래그</span>
            <span className="text-slate-700 font-medium">이동</span>
          </div>
          <div className="flex items-center gap-2.5">
            <span className="text-slate-400 w-10">휠</span>
            <span className="text-slate-700 font-medium">확대/축소</span>
          </div>
          <div className="mt-1.5 pt-1.5 border-t border-slate-100">
            <Link href="/" className="text-blue-500 hover:text-blue-600 font-medium transition-colors">
              ← 대시보드
            </Link>
          </div>
        </div>
      </div>

      {/* 하단 좌측 — 구역 범례 */}
      <div className="absolute bottom-4 left-4 z-10">
        <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 shadow-lg">
          <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-widest mb-2.5">구역</p>
          <div className="space-y-2">
            {ZONE_LEGEND.map(({ fill, border, label }) => (
              <div key={label} className="flex items-center gap-2.5">
                <span className="w-4 h-4 rounded flex-shrink-0 border"
                  style={{ backgroundColor: fill, borderColor: border }} />
                <span className="text-[12px] text-slate-600 font-medium">{label}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* 하단 우측 — 선반 카테고리 범례 */}
      <div className="absolute bottom-4 right-4 z-10">
        <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 shadow-lg">
          <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-widest mb-2.5">선반 카테고리</p>
          <div className="grid grid-cols-2 gap-x-5 gap-y-2">
            {Object.entries(CAT_COLORS).map(([cat, color]) => (
              <div key={cat} className="flex items-center gap-2">
                <span className="w-3.5 h-3.5 rounded-sm flex-shrink-0"
                  style={{ backgroundColor: color }} />
                <span className="text-[12px] text-slate-600 font-medium">{CAT_LABELS[cat]}</span>
              </div>
            ))}
          </div>
          <p className="text-[11px] text-slate-400 mt-2 pt-2 border-t border-slate-100">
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
    <div className="relative w-screen h-screen overflow-hidden bg-white">
      <Canvas
        orthographic
        shadows                          // 그림자 활성화
        camera={{
          position: [0, 220, 65],        // 약간 앞쪽으로 기울여 입체감 부여
          up: [0, 0, -1],               // 화면 위 = 북쪽 (−Z)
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
