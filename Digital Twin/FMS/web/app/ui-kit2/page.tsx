import dynamic from 'next/dynamic'

const UiKit2Content = dynamic(() => import('@/components/ui-kit2/UiKit2Content'), { ssr: false })

export default function UiKit2Page() {
  return <UiKit2Content />
}
