import Link from 'next/link'

export default function Home() {
  return (
    <main className="min-h-screen flex flex-col items-center justify-center gap-6 bg-background">
      <h1 className="text-3xl font-bold text-white">FMS 관제 대시보드</h1>
      <p className="text-slate-400">물류센터 실시간 관제 시스템</p>
      <div className="flex gap-4 flex-wrap justify-center">
        <Link
          href="/ui-kit"
          className="px-6 py-3 bg-blue-600 hover:bg-blue-500 text-white rounded-lg font-semibold transition-colors"
        >
          3D 공장 맵
        </Link>
        <Link
          href="/ui-kit2"
          className="px-6 py-3 bg-purple-700 hover:bg-purple-600 text-white rounded-lg font-semibold transition-colors"
        >
          대시보드 컴포넌트
        </Link>
        <Link
          href="/dashboard"
          className="px-6 py-3 bg-slate-700 hover:bg-slate-600 text-white rounded-lg font-semibold transition-colors"
        >
          대시보드 (준비 중)
        </Link>
      </div>
    </main>
  )
}
