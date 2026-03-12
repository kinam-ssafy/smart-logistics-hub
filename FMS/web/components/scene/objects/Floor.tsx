'use client'

import * as THREE from 'three'

interface FloorProps {
  size?: number
}

export function Floor({ size = 20 }: FloorProps) {
  return (
    <group>
      <mesh rotation-x={-Math.PI / 2} receiveShadow>
        <planeGeometry args={[size, size]} />
        <meshStandardMaterial roughness={1} metalness={0} color="#CBD5E1" />
      </mesh>
      <primitive
        object={new THREE.GridHelper(size, size, '#94A3B8', '#94A3B8')}
        position={[0, 0.002, 0]}
      />
    </group>
  )
}
