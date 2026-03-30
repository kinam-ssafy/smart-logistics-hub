'use client'

import { useMemo } from 'react'
import * as THREE from 'three'

/**
 * MeshToonMaterial용 그라디언트 맵 생성
 * steps=2 → 2단계 명암 (sharp toon)
 * steps=3 → 3단계 명암 (softer toon)
 */
export function useToonGradient(steps: 2 | 3 = 3) {
  return useMemo(() => {
    const colors =
      steps === 2
        ? new Uint8Array([80, 220])
        : new Uint8Array([60, 140, 220])

    const texture = new THREE.DataTexture(
      colors,
      steps,
      1,
      THREE.RedFormat,
    )
    texture.minFilter = THREE.NearestFilter
    texture.magFilter = THREE.NearestFilter
    texture.needsUpdate = true
    return texture
  }, [steps])
}
