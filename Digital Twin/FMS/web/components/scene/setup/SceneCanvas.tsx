'use client'

import { useRef } from 'react'
import { Canvas } from '@react-three/fiber'
import { View } from '@react-three/drei'

/**
 * 페이지 전체에 단일 WebGL Canvas를 제공.
 * 각 ObjectCard는 <View>로 화면 영역만 차지하며 동일 컨텍스트 공유.
 * Canvas를 position:fixed + alpha:true로 올려 HTML 콘텐츠를 투과 표시.
 */
export function SceneCanvas({ children }: { children: React.ReactNode }) {
  const containerRef = useRef<HTMLDivElement>(null!)

  return (
    <div ref={containerRef}>
      {/* fixed Canvas — HTML 위에 올라가되 pointer-events 없음 */}
      <Canvas
        eventSource={containerRef}
        eventPrefix="client"
        style={{
          position: 'fixed',
          top: 0,
          left: 0,
          width: '100vw',
          height: '100vh',
          pointerEvents: 'none',
        }}
        orthographic
        shadows
        dpr={[1, 2]}
        camera={{ position: [10, 10, 10], near: 0.1, far: 1000 }}
        gl={{ alpha: true }}
      >
        <View.Port />
      </Canvas>

      {children}
    </div>
  )
}
