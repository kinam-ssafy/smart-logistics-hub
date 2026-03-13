'use client'

import { useRef, useEffect, useMemo } from 'react'
import * as THREE from 'three'

// ─────────────────────────────────────────────────────────────────────────────
// 선반 치수 (Shelf.tsx 와 동일)
// ─────────────────────────────────────────────────────────────────────────────
const W  = 2.5
const D  = 0.8
const FH = 0.5
const FLOORS = 5
const PT = 0.07   // 기둥 두께
const BT = 0.04   // 빔 두께
const TOTAL_H = FLOORS * FH

// 공유 지오메트리 / 머티리얼 (모든 인스턴스가 재사용)
const POST_GEO  = new THREE.BoxGeometry(PT, TOTAL_H, PT)
const BEAM_GEO  = new THREE.BoxGeometry(W, BT, D)
const BRACE_GEO = new THREE.BoxGeometry(W, PT, PT)
const POST_MAT  = new THREE.MeshBasicMaterial({ color: '#475569' })
const BEAM_MAT  = new THREE.MeshBasicMaterial({ color: '#64748B' })

// 기둥 4개의 로컬 오프셋
const POST_OFFSETS: [number, number][] = [
  [-W / 2 + PT / 2, -D / 2 + PT / 2],
  [-W / 2 + PT / 2,  D / 2 - PT / 2],
  [ W / 2 - PT / 2, -D / 2 + PT / 2],
  [ W / 2 - PT / 2,  D / 2 - PT / 2],
]

export interface ShelfSpec { x: number; z: number }

// ─────────────────────────────────────────────────────────────────────────────
// 모든 선반 프레임을 3개의 InstancedMesh 로 렌더
// draw calls: 3개 고정 (선반 개수와 무관)
// ─────────────────────────────────────────────────────────────────────────────
export function ShelvesInstanced({ specs }: { specs: ShelfSpec[] }) {
  const n = specs.length

  const postRef  = useRef<THREE.InstancedMesh>(null!)
  const beamRef  = useRef<THREE.InstancedMesh>(null!)
  const braceRef = useRef<THREE.InstancedMesh>(null!)

  useEffect(() => {
    const dummy = new THREE.Object3D()
    let pi = 0, bi = 0, bri = 0

    for (const { x, z } of specs) {
      // 기둥 4개
      for (const [ox, oz] of POST_OFFSETS) {
        dummy.position.set(x + ox, TOTAL_H / 2, z + oz)
        dummy.updateMatrix()
        postRef.current.setMatrixAt(pi++, dummy.matrix)
      }

      // 수평 빔 (바닥 포함 floors+1 개)
      for (let f = 0; f <= FLOORS; f++) {
        dummy.position.set(x, f * FH, z)
        dummy.updateMatrix()
        beamRef.current.setMatrixAt(bi++, dummy.matrix)
      }

      // 상단 브레이싱 1개
      dummy.position.set(x, TOTAL_H - PT / 2, z)
      dummy.updateMatrix()
      braceRef.current.setMatrixAt(bri++, dummy.matrix)
    }

    postRef.current.instanceMatrix.needsUpdate  = true
    beamRef.current.instanceMatrix.needsUpdate  = true
    braceRef.current.instanceMatrix.needsUpdate = true
  }, [specs])

  if (n === 0) return null

  return (
    <>
      <instancedMesh ref={postRef}  args={[POST_GEO,  POST_MAT, n * 4]}          frustumCulled={false} />
      <instancedMesh ref={beamRef}  args={[BEAM_GEO,  BEAM_MAT, n * (FLOORS + 1)]} frustumCulled={false} />
      <instancedMesh ref={braceRef} args={[BRACE_GEO, BEAM_MAT, n]}              frustumCulled={false} />
    </>
  )
}
