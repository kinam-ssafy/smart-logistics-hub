'use client'

import { Html } from '@react-three/drei'
import type { BotState as CartState } from './GiraffeBot'

const STATE_INFO: Record<CartState, { label: string; color: string; bg: string }> = {
  CART_STATE_IDLE:     { label: '대기',  color: '#93C5FD', bg: '#1E3A5F' },
  CART_STATE_MOVING:   { label: '이동',  color: '#6EE7B7', bg: '#064E3B' },
  CART_STATE_AVOIDING: { label: '회피',  color: '#FCD34D', bg: '#451A03' },
  CART_STATE_WORKING:  { label: '작업',  color: '#C4B5FD', bg: '#2E1065' },
  CART_STATE_CHARGING: { label: '충전',  color: '#67E8F9', bg: '#0C4A6E' },
  CART_STATE_ERROR:    { label: '오류',  color: '#FCA5A5', bg: '#450A0A' },
}

// last_action_result 표시 설정
const RESULT_INFO: Record<string, { label: string; color: string }> = {
  RESULT_SUCCESS:       { label: '✓ 성공',            color: '#6EE7B7' },
  RESULT_FAILED_GENERIC:{ label: '✗ 실패',            color: '#FCA5A5' },
  RESULT_PICKUP_FAILED: { label: '✗ 피킹 실패',       color: '#FCA5A5' },
  RESULT_PATH_BLOCKED:  { label: '⚠ 경로 차단',       color: '#FCD34D' },
  RESULT_UNKNOWN:       { label: '? 알 수 없음',       color: '#94A3B8' },
}

interface StatusBadgeProps {
  position?:           [number, number, number]
  state?:              CartState
  cartId?:             number
  battery?:            number
  currentMissionId?:   string | null
  lastActionResult?:   string | null
  lastProcessedNodeId?: string | null
  onClose?:            () => void
}

export function StatusBadge({
  position = [0, 3.8, 0],
  state = 'CART_STATE_IDLE',
  cartId = 1,
  battery = 85,
  currentMissionId,
  lastActionResult,
  lastProcessedNodeId,
  onClose,
}: StatusBadgeProps) {
  const info        = STATE_INFO[state]
  const resultInfo  = lastActionResult ? (RESULT_INFO[lastActionResult] ?? { label: lastActionResult, color: '#94A3B8' }) : null
  const batteryColor = battery > 30 ? '#6EE7B7' : '#FCA5A5'

  return (
    <Html position={position} center zIndexRange={[9, 0]}>
      <div
        onClick={(e) => { e.stopPropagation(); onClose?.() }}
        style={{
          background:   'rgba(15,23,42,0.96)',
          border:       `1px solid ${info.color}`,
          borderRadius: '7px',
          padding:      '6px 9px',
          display:      'inline-flex',
          flexDirection:'column',
          gap:          '4px',
          whiteSpace:   'nowrap',
          pointerEvents: onClose ? 'auto' : 'none',
          cursor:       onClose ? 'pointer' : 'default',
          userSelect:   'none',
          boxShadow:    `0 0 10px ${info.color}33`,
          minWidth:     0,
        }}
      >
        {/* 행 1: Cart ID + 상태 */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
          <span style={{ color: '#94A3B8', fontSize: '10px', fontWeight: 600 }}>
            Cart #{cartId}
          </span>
          <span
            style={{
              background:   info.bg,
              border:       `1px solid ${info.color}`,
              borderRadius: '4px',
              padding:      '1px 6px',
              color:        info.color,
              fontSize:     '11px',
              fontWeight:   700,
            }}
          >
            {info.label}
          </span>
        </div>

        {/* 행 2: 배터리 */}
        <div style={{ color: batteryColor, fontSize: '10px', fontWeight: 600 }}>
          🔋 {battery.toFixed(0)}%
        </div>

        {/* 행 3: 현재 미션 ID (있을 때만) */}
        {currentMissionId && (
          <div style={{ color: '#64748B', fontSize: '9px', fontWeight: 500 }}>
            📋 {currentMissionId}
          </div>
        )}

        {/* 행 4: 마지막 액션 결과 (있을 때만) */}
        {resultInfo && (
          <div style={{ color: resultInfo.color, fontSize: '9px', fontWeight: 600 }}>
            {resultInfo.label}
          </div>
        )}

        {/* 행 5: 마지막 노드 (있을 때만) */}
        {lastProcessedNodeId && (
          <div style={{ color: '#475569', fontSize: '9px' }}>
            📍 {lastProcessedNodeId}
          </div>
        )}
      </div>
    </Html>
  )
}
