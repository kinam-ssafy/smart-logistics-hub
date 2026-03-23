'use client'

import { useRef, useEffect, useMemo } from 'react'
import * as THREE from 'three'

// ─────────────────────────────────────────────────────────────────────────────
// 토트 치수 (Tote.tsx 와 동일)
// ─────────────────────────────────────────────────────────────────────────────
const TW = 0.38
const TH = 0.30
const TD = 0.56

const TOTE_GEO = new THREE.BoxGeometry(TW, TH, TD)
// 하이라이트 지오메트리 (윗면 흰 테두리)
const RIM_GEO  = new THREE.BoxGeometry(TW - 0.04, 0.012, TD - 0.04)
const RIM_MAT  = new THREE.MeshBasicMaterial({ color: '#FFFFFF', transparent: true, opacity: 0.15 })

const SLOT_CENTERS = [-1.0, -0.5, 0.0, 0.5, 1.0]

export interface ToteSpec {
  x:     number   // 선반 씬 X
  z:     number   // 선반 씬 Z
  floor: number   // 1~N
  slot:  number   // 1~5
  color: string
}

// ─────────────────────────────────────────────────────────────────────────────
// 색상별 단일 InstancedMesh + 공유 흰 림 InstancedMesh
// draw calls: 색상 수 + 1 (림)
// ─────────────────────────────────────────────────────────────────────────────
export function TotesInstanced({ specs }: { specs: ToteSpec[] }) {
  // 색상별로 그루핑
  const byColor = useMemo(() => {
    const map = new Map<string, ToteSpec[]>()
    for (const s of specs) {
      if (!map.has(s.color)) map.set(s.color, [])
      map.get(s.color)!.push(s)
    }
    return map
  }, [specs])

  if (specs.length === 0) return null

  return (
    <>
      {Array.from(byColor.entries()).map(([color, totes]) => (
        <ColorBatch key={color} color={color} totes={totes} />
      ))}
      {/* 모든 토트의 윗면 하이라이트 (색상 무관, 1 draw call) */}
      <RimBatch specs={specs} />
    </>
  )
}

// ─── 단일 색상 배치 ───
function ColorBatch({ color, totes }: { color: string; totes: ToteSpec[] }) {
  const meshRef = useRef<THREE.InstancedMesh>(null!)
  const mat = useMemo(() => new THREE.MeshBasicMaterial({ color }), [color])

  useEffect(() => {
    const dummy = new THREE.Object3D()
    totes.forEach(({ x, z, floor, slot }, i) => {
      const sx = SLOT_CENTERS[slot - 1]
      const sy = (floor - 1) * 0.5 + 0.04 / 2 + TH / 2 + 0.01
      dummy.position.set(x + sx, sy, z)
      dummy.updateMatrix()
      meshRef.current.setMatrixAt(i, dummy.matrix)
    })
    meshRef.current.instanceMatrix.needsUpdate = true
  }, [totes])

  return (
    <instancedMesh ref={meshRef} args={[TOTE_GEO, mat, totes.length]} frustumCulled={false} />
  )
}

// ─── 흰 림 배치 (전체 토트, 1 draw call) ───
function RimBatch({ specs }: { specs: ToteSpec[] }) {
  const meshRef = useRef<THREE.InstancedMesh>(null!)

  useEffect(() => {
    const dummy = new THREE.Object3D()
    specs.forEach(({ x, z, floor, slot }, i) => {
      const sx = SLOT_CENTERS[slot - 1]
      const sy = (floor - 1) * 0.5 + 0.04 / 2 + TH + 0.01 + 0.006
      dummy.position.set(x + sx, sy, z)
      dummy.updateMatrix()
      meshRef.current.setMatrixAt(i, dummy.matrix)
    })
    meshRef.current.instanceMatrix.needsUpdate = true
  }, [specs])

  return (
    <instancedMesh ref={meshRef} args={[RIM_GEO, RIM_MAT, specs.length]} frustumCulled={false} />
  )
}
