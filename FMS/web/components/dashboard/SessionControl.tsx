'use client'

import { useState } from 'react'

export interface SessionParams {
  name:               string
  description?:       string
  robot_count:        number
  order_rate_per_sec: number
  duration_min:       number
}

export interface ActiveSession {
  session_id: number
  status:     'RUNNING' | 'COMPLETED' | 'ABORTED'
  started_at: string
  name:       string
}

export function SessionControl({
  activeSession,
  onStart,
  onStop,
  className,
}: {
  activeSession?: ActiveSession | null
  onStart?: (params: SessionParams) => void
  onStop?:  (sessionId: number, status: 'COMPLETED' | 'ABORTED') => void
  className?: string
}) {
  const [name, setName]           = useState('기본 시뮬레이션')
  const [robots, setRobots]       = useState(10)
  const [orderRate, setOrderRate] = useState(10)
  const [duration, setDuration]   = useState(30)

  const isRunning = activeSession?.status === 'RUNNING'

  function handleStart() {
    onStart?.({
      name,
      robot_count:        robots,
      order_rate_per_sec: orderRate,
      duration_min:       duration,
    })
  }

  function elapsedSec(startedAt: string) {
    return Math.floor((Date.now() - new Date(startedAt).getTime()) / 1000)
  }

  function fmtDuration(sec: number) {
    const m = Math.floor(sec / 60)
    const s = sec % 60
    return `${m}m ${s}s`
  }

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Section label + running indicator */}
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">세션 관리</p>
        {isRunning && (
          <span className="flex items-center gap-1.5 text-xs text-emerald-400 font-semibold">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
            RUNNING
          </span>
        )}
      </div>

      {/* Running session state */}
      {isRunning && activeSession && (
        <div className="bg-emerald-950/50 border border-emerald-800/50 rounded-xl px-4 py-3.5 flex flex-col gap-3">
          <div>
            <p className="text-sm font-bold text-emerald-300">{activeSession.name}</p>
            <p className="text-xs text-emerald-600 mt-0.5">
              Session #{activeSession.session_id} · {fmtDuration(elapsedSec(activeSession.started_at))} 경과
            </p>
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => onStop?.(activeSession.session_id, 'COMPLETED')}
              className="flex-1 py-2 text-xs font-bold bg-emerald-700 hover:bg-emerald-600 text-white rounded-lg transition-colors"
            >
              완료 종료
            </button>
            <button
              onClick={() => onStop?.(activeSession.session_id, 'ABORTED')}
              className="flex-1 py-2 text-xs font-bold bg-red-800/80 hover:bg-red-700 text-white rounded-lg transition-colors"
            >
              강제 중단
            </button>
          </div>
        </div>
      )}

      {/* Session config form */}
      {!isRunning && (
        <div className="flex flex-col gap-3 flex-1">
          {/* Name input */}
          <div>
            <label className="text-[11px] font-bold tracking-widest uppercase text-slate-500 block mb-1.5">
              세션 이름
            </label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full bg-slate-800/60 border border-white/[0.06] rounded-lg px-3 py-2 text-sm text-white placeholder-slate-600 focus:outline-none focus:border-blue-500/60 focus:bg-slate-800 transition-colors"
              placeholder="시뮬레이션 이름"
            />
          </div>

          {/* 3 stepper controls */}
          <div className="grid grid-cols-3 gap-3">
            {/* Robot count */}
            <div>
              <label className="text-[11px] font-bold tracking-widest uppercase text-slate-500 block mb-1.5">
                로봇 수
              </label>
              <div className="flex items-center gap-1 bg-slate-800/60 rounded-lg p-1">
                <button
                  onClick={() => setRobots(Math.max(1, robots - 1))}
                  className="w-7 h-7 bg-slate-700 hover:bg-slate-600 rounded-lg text-white text-sm font-bold transition-colors flex items-center justify-center"
                >
                  −
                </button>
                <span className="flex-1 text-center text-sm font-bold text-white tabular-nums">{robots}</span>
                <button
                  onClick={() => setRobots(Math.min(20, robots + 1))}
                  className="w-7 h-7 bg-slate-700 hover:bg-slate-600 rounded-lg text-white text-sm font-bold transition-colors flex items-center justify-center"
                >
                  +
                </button>
              </div>
            </div>

            {/* Order rate */}
            <div>
              <label className="text-[11px] font-bold tracking-widest uppercase text-slate-500 block mb-1.5">
                주문/초
              </label>
              <div className="flex items-center gap-1 bg-slate-800/60 rounded-lg p-1">
                <button
                  onClick={() => setOrderRate(Math.max(1, orderRate - 1))}
                  className="w-7 h-7 bg-slate-700 hover:bg-slate-600 rounded-lg text-white text-sm font-bold transition-colors flex items-center justify-center"
                >
                  −
                </button>
                <span className="flex-1 text-center text-sm font-bold text-white tabular-nums">{orderRate}</span>
                <button
                  onClick={() => setOrderRate(Math.min(50, orderRate + 1))}
                  className="w-7 h-7 bg-slate-700 hover:bg-slate-600 rounded-lg text-white text-sm font-bold transition-colors flex items-center justify-center"
                >
                  +
                </button>
              </div>
            </div>

            {/* Duration */}
            <div>
              <label className="text-[11px] font-bold tracking-widest uppercase text-slate-500 block mb-1.5">
                시간(분)
              </label>
              <div className="flex items-center gap-1 bg-slate-800/60 rounded-lg p-1">
                <button
                  onClick={() => setDuration(Math.max(1, duration - 5))}
                  className="w-7 h-7 bg-slate-700 hover:bg-slate-600 rounded-lg text-white text-sm font-bold transition-colors flex items-center justify-center"
                >
                  −
                </button>
                <span className="flex-1 text-center text-sm font-bold text-white tabular-nums">{duration}</span>
                <button
                  onClick={() => setDuration(Math.min(120, duration + 5))}
                  className="w-7 h-7 bg-slate-700 hover:bg-slate-600 rounded-lg text-white text-sm font-bold transition-colors flex items-center justify-center"
                >
                  +
                </button>
              </div>
            </div>
          </div>

          {/* Start button */}
          <button
            onClick={handleStart}
            className="mt-auto w-full py-2.5 text-sm font-bold bg-blue-600 hover:bg-blue-500 active:bg-blue-700 text-white rounded-lg transition-colors"
          >
            ▶ 시뮬레이션 시작
          </button>
        </div>
      )}
    </div>
  )
}
