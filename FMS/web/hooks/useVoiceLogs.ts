'use client'

import { useState, useEffect } from 'react'
import type { VoiceLogItem } from '@/components/dashboard/VoiceLogPanel'

const POLL_INTERVAL_MS = 5_000

export function useVoiceLogs() {
  const [logs, setLogs] = useState<VoiceLogItem[]>([])

  useEffect(() => {
    const apiUrl = process.env.NEXT_PUBLIC_FMS_API_URL
    if (!apiUrl) return

    async function fetchLogs() {
      try {
        const res = await fetch(`${apiUrl}/api/voice/logs`)
        if (!res.ok) return
        const data: VoiceLogItem[] = await res.json()
        setLogs(data)
      } catch {
        // 백엔드 미연결 시 무시
      }
    }

    fetchLogs()
    const id = setInterval(fetchLogs, POLL_INTERVAL_MS)
    return () => clearInterval(id)
  }, [])

  return logs
}
