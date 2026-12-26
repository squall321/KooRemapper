// 세션 화면 왼쪽의 세션 목록 — 작은 그림 · 이름 · 한 줄 요지로 다른 세션으로 바로 옮긴다(넓은 화면에서만)
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Plus, Search } from 'lucide-react'
import { listSessions } from '@/shared/api/endpoints'
import type { SessionSummary } from '@/shared/api/types'
import { Spinner, buttonClass } from '@/shared/ui/ui'
import { DeckThumb } from '@/shared/components/DeckThumb'
import { cn } from '@/shared/lib/cn'
import { briefLine } from './brief'

export function SessionRail({ current }: { current: SessionSummary }) {
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  useEffect(() => { const t = setTimeout(() => setQ(text.trim()), 300); return () => clearTimeout(t) }, [text])
  const list = useQuery({ queryKey: ['sessions', 'rail', q], queryFn: () => listSessions({ q, limit: 30, brief: true }), placeholderData: (prev) => prev, staleTime: 30_000 })
  const items = list.data?.items ?? []
  // 지금 세션이 목록 밖(오래된 세션)이어도 맨 위에 보인다
  const rows = !q && items.length && !items.some((s) => s.id === current.id) ? [current, ...items] : items
  return (
    <aside aria-label="다른 세션" className="sticky top-5 hidden max-h-[calc(100vh-100px)] flex-col gap-3 self-start xl:flex">
      <div className="flex gap-2">
        <label className="relative flex-1">
          <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" aria-hidden />
          <input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="세션 찾기" aria-label="다른 세션 찾기"
                 className="h-9 w-full rounded-lg border border-border bg-surface pl-8 pr-2 text-sm outline-none focus:border-primary" />
        </label>
        <Link to="/sessions?new=1" className={buttonClass('outline', 'md', 'px-2.5')} aria-label="새 세션" title="새 세션"><Plus size={16} aria-hidden /></Link>
      </div>
      <ul className="-mx-1 min-h-0 flex-1 space-y-1 overflow-y-auto px-1 pb-1">
        {rows.map((s) => {
          const on = s.id === current.id
          return (
            <li key={s.id}>
              <Link to={`/sessions/${s.id}`} aria-current={on ? 'page' : undefined}
                    className={cn('flex items-center gap-2.5 rounded-xl border p-2', on ? 'border-edge bg-soft' : 'border-transparent hover:border-border hover:bg-surface')}>
                <DeckThumb sessionId={s.id} fileId={s.brief?.file_id ?? s.main_deck?.file_id} className="h-10 w-14" />
                <span className="min-w-0 flex-1">
                  <span className={cn('block truncate text-[13px]', on ? 'font-semibold' : 'font-medium')}>{s.name}</span>
                  <span className="block truncate text-xs text-muted">{briefLine(s)}</span>
                </span>
                {!!s.activity?.running && <Spinner className="text-primary" />}
              </Link>
            </li>
          )
        })}
        {list.isLoading && <li className="p-4 text-center"><Spinner /></li>}
        {q && !list.isFetching && !items.length && <li className="px-2 py-4 text-sm text-muted">걸리는 세션이 없습니다.</li>}
      </ul>
      {!!list.data && list.data.total > items.length && <Link to={`/sessions${q ? `?q=${encodeURIComponent(q)}` : ''}`} className="px-1 text-xs text-primary hover:underline">전체 {list.data.total.toLocaleString()}개 보기</Link>}
    </aside>
  )
}
