'use client'

import { Html } from '@react-three/drei'

interface ZoneLabelProps {
  position?: [number, number, number]
  zone?: string
  label?: string
}

const ZONE_COLORS: Record<string, string> = {
  A: '#60A5FA',
  B: '#34D399',
  C: '#FBBF24',
  D: '#F472B6',
  E: '#A78BFA',
  F: '#FB923C',
  G: '#94A3B8',
}

/**
 * 구역 표시 HTML 오버레이
 * Three.js 씬 위에 HTML 요소를 띄움 (CSS2DRenderer 방식)
 */
export function ZoneLabel({
  position = [0, 0.5, 0],
  zone = 'A',
  label = '음식/음료',
}: ZoneLabelProps) {
  const color = ZONE_COLORS[zone] ?? '#94A3B8'

  return (
    <Html position={position} center>
      <div
        style={{
          background: 'rgba(15, 23, 42, 0.88)',
          border: `1.5px solid ${color}`,
          borderRadius: '8px',
          padding: '4px 10px',
          color: '#E2E8F0',
          fontSize: '12px',
          fontWeight: 600,
          whiteSpace: 'nowrap',
          backdropFilter: 'blur(6px)',
          userSelect: 'none',
          pointerEvents: 'none',
        }}
      >
        <span style={{ color }}>{zone}구역</span>
        {' · '}
        {label}
      </div>
    </Html>
  )
}
