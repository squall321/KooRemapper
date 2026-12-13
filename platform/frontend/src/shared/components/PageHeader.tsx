import type { ReactNode } from 'react'
import { usePageTitle } from '@/shared/lib/title'

// 화면 머리 — 제목은 브라우저 탭 제목(「제목 · DynaForge」)에도 쓴다
export function PageHeader({ title, desc, actions }: { title: string; desc?: ReactNode; actions?: ReactNode }) {
  usePageTitle(title)
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold break-words">{title}</h1>
        {desc && <p className="text-sm text-muted mt-0.5">{desc}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}
