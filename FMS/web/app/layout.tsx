import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'FMS — 물류센터 관제',
  description: 'Fleet Management System 실시간 관제 대시보드',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  )
}
