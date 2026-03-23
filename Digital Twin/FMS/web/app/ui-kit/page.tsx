'use client'

import dynamic from 'next/dynamic'

// Three.js는 브라우저 전용 — SSR 비활성화
const UiKitContent = dynamic(
  () => import('@/components/ui-kit/UiKitContent'),
  { ssr: false },
)

export default function UiKitPage() {
  return <UiKitContent />
}
