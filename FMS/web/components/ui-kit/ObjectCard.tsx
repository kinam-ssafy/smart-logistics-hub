'use client'

import { Canvas } from '@react-three/fiber'
import { IsometricSetup } from '@/components/scene/setup/IsometricSetup'
import { cn } from '@/lib/utils'

interface ObjectCardProps {
  title: string
  description?: string
  zoom?: number
  className?: string
  canvasHeight?: string
  children: React.ReactNode
}

/**
 * 단독 Canvas를 사용하는 미니 오브젝트 카드.
 * UI Kit 단일 씬 뷰에서는 사용하지 않음.
 * 향후 개별 컴포넌트 프리뷰가 필요한 경우 사용.
 */
export function ObjectCard({
  title,
  description,
  zoom = 50,
  className,
  canvasHeight = 'h-52',
  children,
}: ObjectCardProps) {
  return (
    <div className={cn('rounded-xl overflow-hidden border border-slate-700 bg-slate-800', className)}>
      <div className={cn(canvasHeight, 'bg-slate-950 relative')}>
        <Canvas
          orthographic
          shadows
          dpr={[1, 2]}
          camera={{ position: [10, 10, 10], zoom, near: 0.1, far: 1000 }}
        >
          <IsometricSetup zoom={zoom} enableControls={false} />
          {children}
        </Canvas>
      </div>
      <div className="px-4 py-3">
        <p className="text-sm font-semibold text-white">{title}</p>
        {description && (
          <p className="text-xs text-slate-400 mt-0.5">{description}</p>
        )}
      </div>
    </div>
  )
}
