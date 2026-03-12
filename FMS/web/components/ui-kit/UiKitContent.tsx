'use client'

import { useState, useRef } from 'react'
import Link from 'next/link'
import { Canvas, useFrame } from '@react-three/fiber'
import { MapControls } from '@react-three/drei'
import * as THREE from 'three'
import { Floor } from '@/components/scene/objects/Floor'
import { Shelf } from '@/components/scene/objects/Shelf'
import { Tote, getTotePosition } from '@/components/scene/objects/Tote'
import { GiraffeBot } from '@/components/scene/objects/GiraffeBot'
import { CartPath } from '@/components/scene/objects/CartPath'
import { StatusBadge } from '@/components/scene/objects/StatusBadge'
import { FloorZone } from '@/components/scene/objects/FloorZone'
import { Wall } from '@/components/scene/objects/Wall'
import { useRobotWebSocket, type RobotData } from '@/hooks/useRobotWebSocket'

// ─────────────────────────────────────────────────────────────────────────────
// 공장 경계선
// ─────────────────────────────────────────────────────────────────────────────
function FactoryBorder() {
  const W = 50, D = 28, Y = 0.012, T = 0.18
  return (
    <>
      {([
        { pos: [ 0,  Y, -14] as [number,number,number], size: [W+T, 0.04, T] as [number,number,number] },
        { pos: [ 0,  Y,  14] as [number,number,number], size: [W+T, 0.04, T] as [number,number,number] },
        { pos: [-25, Y,   0] as [number,number,number], size: [T, 0.04, D+T] as [number,number,number] },
        { pos: [ 25, Y,   0] as [number,number,number], size: [T, 0.04, D+T] as [number,number,number] },
      ]).map(({ pos, size }, i) => (
        <mesh key={i} position={pos}>
          <boxGeometry args={size} />
          <meshBasicMaterial color="#0F172A" />
        </mesh>
      ))}
    </>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// 선반 헬퍼
// ─────────────────────────────────────────────────────────────────────────────
function LoadedShelf({ pos, color, floors = 3 }: {
  pos: [number, number, number]; color: string; floors?: number
}) {
  return (
    <group position={pos}>
      <Shelf />
      {Array.from({ length: floors }, (_, fi) =>
        [1, 2, 3, 4, 5].map((slot) => (
          <Tote key={`${fi}-${slot}`} position={getTotePosition(fi + 1, slot)} color={color} />
        )),
      )}
    </group>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// DynamicRobot
//   - useFrame으로 목표 위치/yaw 를 매 프레임 lerp → 부드러운 이동
//   - StatusBadge가 group 자식 → 로봇을 자동으로 따라다님
//   - 같은 로봇을 다시 클릭해야 뱃지가 닫힘 (토글)
// ─────────────────────────────────────────────────────────────────────────────
function DynamicRobot({
  data,
  selected,
  onToggle,
}: {
  data:     RobotData
  selected: boolean
  onToggle: () => void
}) {
  const groupRef = useRef<THREE.Group>(null!)
  // 목표값 ref (state 변화 없이 매 프레임 읽기)
  const target = useRef({ x: data.x, z: data.z, yaw: data.yaw })
  target.current = { x: data.x, z: data.z, yaw: data.yaw }

  useFrame((_, delta) => {
    if (!groupRef.current) return
    const t = Math.min(1, delta * 6)  // lerp 계수

    groupRef.current.position.x += (target.current.x - groupRef.current.position.x) * t
    groupRef.current.position.z += (target.current.z - groupRef.current.position.z) * t

    // yaw lerp — ±π 경계 처리
    let dy = target.current.yaw - groupRef.current.rotation.y
    while (dy >  Math.PI) dy -= 2 * Math.PI
    while (dy < -Math.PI) dy += 2 * Math.PI
    groupRef.current.rotation.y += dy * t
  })

  return (
    // 초기 position 설정 후 useFrame이 이어받음
    <group ref={groupRef} position={[data.x, 0, data.z]}>
      {/* yaw=0, position=[0,0,0]: 모두 outer group에서 처리 */}
      <GiraffeBot
        state={data.state}
        position={[0, 0, 0]}
        yaw={0}
        liftRatio={data.liftRatio}
        onClick={onToggle}
      />
      {selected && (
        <StatusBadge
          state={data.state}
          cartId={data.id}
          battery={data.battery}
          currentMissionId={data.currentMissionId}
          lastActionResult={data.lastActionResult}
          lastProcessedNodeId={data.lastProcessedNodeId}
          position={[0, 4.5, 0]}
        />
      )}
    </group>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// 공장 씬
// ─────────────────────────────────────────────────────────────────────────────
const COL_COLOR: Record<number, string> = {
  [-10]: '#EF4444',
  [-5]:  '#EAB308',
  [0]:   '#22C55E',
  [5]:   '#3B82F6',
  [10]:  '#A855F7',
}

function FactoryScene({
  robots,
  selectedIds,
  onToggle,
}: {
  robots:      Map<number, RobotData>
  selectedIds: Set<number>
  onToggle:    (id: number) => void
}) {
  return (
    <>
      <ambientLight intensity={0.9} />
      <directionalLight
        position={[20, 35, 15]} intensity={1.5} castShadow
        shadow-mapSize-width={4096} shadow-mapSize-height={4096}
        shadow-camera-left={-40}  shadow-camera-right={40}
        shadow-camera-top={30}    shadow-camera-bottom={-30}
      />
      <directionalLight position={[-20, 20, -10]} intensity={0.35} />

      <Floor size={80} />
      <FactoryBorder />

      {/* 뒷면 벽 */}
      <Wall length={50} axis="x" position={[0,  0, -14]} windows={6} />
      <Wall length={28} axis="z" position={[-25, 0,  0]} windows={3} />

      {/* 구역 바닥 */}
      <FloorZone type="outbound" width={14} depth={9} position={[-17, 0, -9]} showLabel />
      <FloorZone type="restock"  width={14} depth={9} position={[ 17, 0, -9]} showLabel />
      <FloorZone type="inbound"  width={14} depth={9} position={[-17, 0,  9]} showLabel />
      <FloorZone type="charging" width={14} depth={9} position={[ 17, 0,  9]} showLabel />

      {/* 선반 4행 × 5열 */}
      {([-10, -5, 0, 5, 10] as const).map((x) => (
        <group key={x}>
          <LoadedShelf pos={[x, 0, -8]} color={COL_COLOR[x]} floors={5} />
          <LoadedShelf pos={[x, 0, -4]} color={COL_COLOR[x]} floors={3} />
          <LoadedShelf pos={[x, 0,  4]} color={COL_COLOR[x]} floors={2} />
          <LoadedShelf pos={[x, 0,  8]} color={COL_COLOR[x]} floors={1} />
        </group>
      ))}

      {/* 카트 경로 */}
      <CartPath points={[[-17,0.05,6],[-17,0.05,0],[-12,0.05,0],[-12,0.05,-3]]} color="#6EE7B7" />
      <CartPath points={[[-10,0.05,-6],[-10,0.05,-1],[-17,0.05,-1],[-17,0.05,-6]]} color="#86EFAC" />
      <CartPath points={[[17,0.05,-5],[17,0.05,-2],[12,0.05,-2]]} color="#93C5FD" />
      <CartPath points={[[5,0.05,5],[5,0.05,9],[10,0.05,9]]} color="#FCD34D" />

      {/* 로봇 (WebSocket 데이터 기반) */}
      {Array.from(robots.values()).map((robot) => (
        <DynamicRobot
          key={robot.id}
          data={robot}
          selected={selectedIds.has(robot.id)}
          onToggle={() => onToggle(robot.id)}
        />
      ))}
    </>
  )
}

// ─────────────────────────────────────────────────────────────────────────────
// 페이지
// ─────────────────────────────────────────────────────────────────────────────
export default function UiKitContent() {
  // 여러 대 동시 선택 가능
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set())

  function toggleRobot(id: number) {
    setSelectedIds((prev) => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  // WebSocket — 백엔드 URL 미설정 시 기본 데모 데이터 사용
  const WS_URL = process.env.NEXT_PUBLIC_FMS_WS_URL  // e.g. ws://localhost:8080/ws
  const { robots, connected } = useRobotWebSocket(WS_URL)

  return (
    <div className="relative w-screen h-screen overflow-hidden bg-slate-950">

      {/* 헤더 */}
      <header className="absolute top-0 left-0 right-0 z-10 flex items-center justify-between
                         px-6 py-3 bg-slate-900/90 backdrop-blur-sm border-b border-slate-700">
        <div className="flex items-center gap-3">
          <div>
            <h1 className="text-base font-bold text-white">FMS — 공장 맵</h1>
            <p className="text-xs text-slate-400 mt-0.5">
              로봇 {robots.size}기 · 선반 20개 · 로봇 클릭 → 상태 토글
            </p>
          </div>
          {/* WS 연결 상태 */}
          <span className={`text-xs px-2 py-0.5 rounded-full border ${
            WS_URL
              ? connected
                ? 'border-emerald-500 text-emerald-400 bg-emerald-950'
                : 'border-red-500 text-red-400 bg-red-950'
              : 'border-slate-600 text-slate-500 bg-slate-900'
          }`}>
            {WS_URL ? (connected ? '● LIVE' : '○ 재연결 중') : '● DEMO'}
          </span>
        </div>
        <div className="flex items-center gap-4 text-xs">
          {[
            ['text-blue-400',    '대기'],
            ['text-emerald-400', '이동'],
            ['text-amber-400',   '회피'],
            ['text-purple-400',  '작업'],
            ['text-cyan-400',    '충전'],
            ['text-red-400',     '오류'],
          ].map(([cls, label]) => (
            <span key={label} className={`${cls} font-medium`}>● {label}</span>
          ))}
          <Link href="/" className="ml-4 text-slate-400 hover:text-white transition-colors">← 홈</Link>
        </div>
      </header>

      <Canvas
        orthographic shadows dpr={[1, 2]}
        camera={{ position: [50, 50, 50], zoom: 35, near: 0.1, far: 3000 }}
        style={{ position: 'absolute', inset: 0 }}
        onCreated={({ camera }) => {
          camera.lookAt(0, 0, 0)
          if (camera instanceof THREE.OrthographicCamera) {
            camera.zoom = 35
            camera.updateProjectionMatrix()
          }
        }}
      >
        <MapControls
          enableRotate={false} enableDamping dampingFactor={0.05}
          target={[0, 0, 0]} minZoom={8} maxZoom={300}
        />
        <FactoryScene
          robots={robots}
          selectedIds={selectedIds}
          onToggle={toggleRobot}
        />
      </Canvas>

      <div className="absolute bottom-4 right-5 z-10 text-xs text-slate-600 select-none">
        스크롤: 줌 &nbsp;|&nbsp; 우클릭+드래그: 이동 &nbsp;|&nbsp; 로봇 클릭: 상태 토글
      </div>
    </div>
  )
}
