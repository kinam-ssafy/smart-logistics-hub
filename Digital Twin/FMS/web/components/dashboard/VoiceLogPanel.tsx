'use client'

import { useState, useCallback } from 'react'

export interface VoiceLogItem {
  id:         number
  text:       string
  source:     string
  created_at: string
}

function timeAgo(ts: string) {
  const sec = Math.floor((Date.now() - new Date(ts).getTime()) / 1000)
  if (sec < 60)   return `${sec}초 전`
  if (sec < 3600) return `${Math.floor(sec / 60)}분 전`
  return `${Math.floor(sec / 3600)}시간 전`
}

export function VoiceLogPanel({
  logs,
  maxRows = 10,
  className,
  onTTS,
}: {
  logs:       VoiceLogItem[]
  maxRows?:   number
  className?: string
  /** TTS 전송 콜백 — 외부 API 연결 시 사용 */
  onTTS?:     (text: string) => Promise<void>
}) {
  const [ttsText, setTtsText] = useState('')
  const [sending, setSending] = useState(false)

  const handleSend = useCallback(async () => {
    const trimmed = ttsText.trim()
    if (!trimmed || sending) return
    setSending(true)
    try {
      if (onTTS) {
        await onTTS(trimmed)
      } else {
        // TODO: 외부 TTS API 연결
        console.log('[TTS] 전송 예정:', trimmed)
      }
      setTtsText('')
    } catch (e) {
      console.error('TTS 전송 실패:', e)
    } finally {
      setSending(false)
    }
  }, [ttsText, sending, onTTS])

  return (
    <div
      className={`bg-slate-900 border border-white/[0.06] rounded-2xl shadow-xl shadow-black/30 p-6 h-full flex flex-col gap-4${className ? ` ${className}` : ''}`}
    >
      {/* Header */}
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-bold tracking-widest uppercase text-slate-500">음성 로그</p>
        {logs.length > 0 && (
          <span className="text-xs text-teal-400 bg-teal-950/60 border border-teal-700/50 rounded-md px-2 py-0.5 font-semibold">
            {logs.length}건
          </span>
        )}
      </div>

      {/* Log list */}
      <div className="flex flex-col gap-2 overflow-y-auto pr-0.5 flex-1" style={{ maxHeight: `${maxRows * 56}px` }}>
        {logs.length === 0 && (
          <span className="text-xs text-slate-600 bg-slate-800/60 rounded-md px-2 py-0.5">음성 로그 없음</span>
        )}
        {logs.map((log) => {
          const isTts = log.source === 'tts'
          return (
            <div
              key={log.id}
              className={`flex gap-3 items-start rounded-xl border-l-2 px-3 py-2.5 ${isTts ? 'border-l-violet-500 bg-violet-950/30' : 'border-l-teal-500 bg-teal-950/30'}`}
            >
              <span className={`text-[10px] font-bold rounded px-1 py-0.5 flex-shrink-0 mt-0.5 bg-slate-800/60 tabular-nums leading-none ${isTts ? 'text-violet-400' : 'text-teal-400'}`}>
                {isTts ? 'TTS' : 'STT'}
              </span>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs text-slate-600 ml-auto flex-shrink-0">
                    {timeAgo(log.created_at)}
                  </span>
                </div>
                <p className={`text-xs mt-1 leading-snug opacity-90 ${isTts ? 'text-violet-300' : 'text-teal-300'}`}>
                  {log.text}
                </p>
              </div>
            </div>
          )
        })}
      </div>

      {/* TTS input */}
      <div className="pt-3 border-t border-white/[0.06]">
        <p className="text-[10px] font-bold tracking-widest uppercase text-slate-500 mb-2">TTS 전송</p>
        <div className="flex gap-2">
          <input
            type="text"
            value={ttsText}
            onChange={(e) => setTtsText(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') handleSend() }}
            placeholder="음성으로 전달할 텍스트 입력..."
            className="flex-1 bg-slate-800/80 border border-white/[0.08] rounded-lg px-3 py-2 text-xs text-white placeholder-slate-600 focus:outline-none focus:border-violet-500/50 focus:ring-1 focus:ring-violet-500/30"
          />
          <button
            onClick={handleSend}
            disabled={!ttsText.trim() || sending}
            className="px-3 py-2 rounded-lg text-xs font-semibold bg-violet-600 hover:bg-violet-500 text-white transition-colors disabled:opacity-40 disabled:cursor-not-allowed flex-shrink-0"
          >
            {sending ? '...' : '전송'}
          </button>
        </div>
      </div>
    </div>
  )
}
