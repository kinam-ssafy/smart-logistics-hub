'use client'

import { useEffect } from 'react'
import { useThree } from '@react-three/fiber'
import { MapControls } from '@react-three/drei'
import * as THREE from 'three'

interface IsometricSetupProps {
  zoom?: number
  enableControls?: boolean
}

/**
 * 카메라를 (10,10,10)에 배치하고 origin을 향하도록 lookAt 명시적 설정
 * OrthographicCamera 컴포넌트 대신 useThree로 직접 제어해야
 * 카메라가 실제로 origin을 바라봄이 보장됨
 */
function CameraController({ zoom }: { zoom: number }) {
  const { camera } = useThree()

  useEffect(() => {
    camera.position.set(10, 10, 10)
    camera.lookAt(0, 0, 0)
    if (camera instanceof THREE.OrthographicCamera) {
      camera.zoom = zoom
      camera.updateProjectionMatrix()
    }
  }, [camera, zoom])

  return null
}

export function IsometricSetup({
  zoom = 50,
  enableControls = true,
}: IsometricSetupProps) {
  return (
    <>
      <CameraController zoom={zoom} />

      <ambientLight intensity={0.6} />
      <directionalLight
        position={[8, 14, 8]}
        intensity={1.4}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
      />

      {enableControls && (
        <MapControls
          enableRotate={false}
          enableDamping
          dampingFactor={0.05}
          target={[0, 0, 0]}
        />
      )}
    </>
  )
}
