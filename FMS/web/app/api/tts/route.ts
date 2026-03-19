import { NextRequest, NextResponse } from 'next/server'

export async function POST(req: NextRequest) {
  const ttsUrl = process.env.TTS_URL
  if (!ttsUrl) {
    return NextResponse.json({ error: 'TTS_URL not configured' }, { status: 500 })
  }

  const { text } = await req.json()
  if (!text || typeof text !== 'string' || !text.trim()) {
    return NextResponse.json({ error: 'text is required' }, { status: 400 })
  }

  const response = await fetch(ttsUrl, {
    method:  'POST',
    headers: { 'Content-Type': 'application/json' },
    body:    JSON.stringify({ text: text.trim() }),
    signal:  AbortSignal.timeout(10_000),
  })

  // 백엔드 voice_logs 테이블에도 저장 (실패해도 TTS 응답은 정상 반환)
  const fmsApiUrl = process.env.NEXT_PUBLIC_FMS_API_URL
  if (fmsApiUrl) {
    fetch(`${fmsApiUrl}/api/voice`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ text: text.trim() }),
    }).catch(() => {})
  }

  const body = await response.text()
  return new NextResponse(body, {
    status:  response.status,
    headers: { 'Content-Type': 'application/json' },
  })
}
