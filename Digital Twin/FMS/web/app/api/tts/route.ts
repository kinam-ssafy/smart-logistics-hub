// TTS 요청은 Rust 백엔드(NEXT_PUBLIC_FMS_API_URL/api/tts)에서 직접 처리합니다.
// FMSDashboard.tsx의 onTTS 콜백이 Rust 엔드포인트를 직접 호출하므로
// 이 Next.js 라우트는 더 이상 사용하지 않습니다.
export async function POST() {
  return new Response(JSON.stringify({ error: 'use /api/tts on FMS backend directly' }), {
    status: 410,
    headers: { 'Content-Type': 'application/json' },
  })
}
