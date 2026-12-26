// 이름 · 값 · 덧붙임 한 줄 — 화면 머리에서 이것이 무엇인지 한눈에 읽는 칸
import type { ReactNode } from 'react'
import { cn } from '@/shared/lib/cn'

export interface Fact { name: string; value: ReactNode; sub?: string | null; title?: string; /** 좁은 화면에서 한 줄을 다 쓴다 */ wide?: boolean }

export function FactList({ rows, className }: { rows: Fact[]; className?: string }) {
  return (
    <dl className={cn('grid grid-flow-row-dense grid-cols-2 gap-x-8 gap-y-3 sm:flex sm:flex-wrap', className)}>
      {rows.map((r) => (
        <div key={r.name} className={cn('min-w-0', r.wide && 'col-span-2 sm:col-span-1')}>
          <dt className="text-xs text-muted">{r.name}</dt>
          <dd className="truncate text-[15px] font-semibold tabular-nums" title={r.title ?? (typeof r.value === 'string' ? r.value : undefined)}>{r.value}</dd>
          {r.sub && <dd className="truncate text-xs text-muted" title={r.sub}>{r.sub}</dd>}
        </div>
      ))}
    </dl>
  )
}
