import dynamic from 'next/dynamic'

// Three.js는 브라우저 전용 — SSR 비활성화
const FMSDashboard = dynamic(
  () => import('@/components/FMSDashboard'),
  { ssr: false },
)

export default function Home() {
  return <FMSDashboard />
}
