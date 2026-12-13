// 쪽 넘김 — 서버가 준 total 로 끝을 안다(「다음」 이 빈 쪽으로 가지 않는다) · 「n–m / 전체 N」
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button } from '@/shared/ui/ui'

interface PaginationProps {
  offset: number
  limit: number
  /** 이 쪽에 온 줄 수 */
  count: number
  /** 자르기 전 전체 수(서버의 total) — 없으면 count < limit 로 끝을 짐작한다 */
  total?: number | null
  onChange: (offset: number) => void
  className?: string
}

export function Pagination({ offset, limit, count, total, onChange, className }: PaginationProps) {
  const known = typeof total === 'number'
  // 한 쪽에 다 들어가면 그리지 않는다
  if (known ? total! <= limit && offset === 0 : count === 0 && offset === 0) return null
  const from = count ? offset + 1 : 0
  const to = offset + count
  const atStart = offset <= 0
  const atEnd = known ? offset + limit >= total! : count < limit
  const pages = known ? Math.max(1, Math.ceil(total! / limit)) : null
  const page = Math.floor(offset / limit) + 1

  return (
    <nav className={className ?? 'flex items-center gap-2'} aria-label="쪽 넘김">
      <Button variant="outline" size="sm" disabled={atStart} onClick={() => onChange(Math.max(0, offset - limit))}>
        <ChevronLeft className="h-4 w-4" aria-hidden />
        이전
      </Button>
      <span className="text-sm text-muted tabular-nums" aria-live="polite">
        {from}–{to}{known && <> / 전체 {total}</>}{pages && pages > 1 && <span className="text-xs"> · {page}/{pages}쪽</span>}
      </span>
      <Button variant="outline" size="sm" disabled={atEnd} onClick={() => onChange(offset + limit)}>
        다음
        <ChevronRight className="h-4 w-4" aria-hidden />
      </Button>
    </nav>
  )
}
