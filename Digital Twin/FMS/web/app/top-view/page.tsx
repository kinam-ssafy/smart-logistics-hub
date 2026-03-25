import dynamic from 'next/dynamic'

// Three.js는 브라우저 전용 — SSR 비활성화
const TopView = dynamic(
  () => import('@/components/TopView'),
  { ssr: false },
)

export default function TopViewPage() {
  return <TopView />
}
