// 세션 고르기 — 서버에서 찾고(q) 쪽으로 넘긴다(total) — 가져갈 내 세션 · 두 번째 덱 고르기가 첫 200 개만 보던 것을 넘는다
import { useEffect, useId, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { listSessions } from '@/shared/api/endpoints'
import type { SessionSummary } from '@/shared/api/types'
import { Input, Select, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'

const LIMIT = 50

export function SessionPicker({ scope = 'all', exclude, value, onChange, placeholder = '세션…', groupByTask = false, onEmpty, label: name = '세션' }: {
  scope?: 'all' | 'mine' | 'shared'
  exclude?: string
  value: string
  onChange: (id: string, s: SessionSummary | null) => void
  placeholder?: string
  /** 과제(task_key)로 묶어 보인다 */
  groupByTask?: boolean
  /** 찾는 글 없이도 고를 세션이 하나도 없을 때 대신 그릴 것 */
  onEmpty?: React.ReactNode
  /** 한 화면에 고르기가 둘이면 무엇을 고르는 칸인지 — 「견줄 세션」 */
  label?: string
}) {
  const id = useId()
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  const [offset, setOffset] = useState(0)
  const [picked, setPicked] = useState<SessionSummary | null>(null)
  useEffect(() => { const t = setTimeout(() => { setQ(text.trim()); setOffset(0) }, 300); return () => clearTimeout(t) }, [text])
  const sessions = useQuery({
    queryKey: ['sessions', 'pick', scope, q, offset],
    queryFn: () => listSessions({ scope, q, limit: LIMIT, offset }),
    placeholderData: (prev) => prev,
  })
  const items = useMemo(() => (sessions.data?.items ?? []).filter((s) => s.id !== exclude), [sessions.data, exclude])
  const groups = useMemo(() => {
    if (!groupByTask) return [['', items] as const]
    const m = new Map<string, SessionSummary[]>()
    for (const s of items) { const k = s.task_key || '과제 없음'; m.set(k, [...(m.get(k) ?? []), s]) }
    return [...m].sort(([x], [y]) => (x === '과제 없음' ? 1 : y === '과제 없음' ? -1 : x.localeCompare(y)))
  }, [items, groupByTask])

  if (sessions.isLoading) return <Spinner />
  if (sessions.isError) return <QueryError error={sessions.error} onRetry={() => sessions.refetch()} what="세션 목록을 불러오지 못했습니다" />
  if (!q && offset === 0 && !items.length && onEmpty) return <>{onEmpty}</>
  const total = sessions.data?.total ?? 0
  const label = (s: SessionSummary) => `${s.name}${s.mine === false ? ` (${s.owner?.display_name || s.owner?.email || '공유'})` : ''}`
  // 고른 세션이 지금 쪽에 없어도 칸에서 사라지지 않게
  const keepPicked = picked && value === picked.id && !items.some((s) => s.id === picked.id)

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <Input type="search" className="h-8 w-40 text-xs" placeholder="세션 찾기" value={text} onChange={(e) => setText(e.target.value)}
             aria-label={`${name} 찾기`} aria-controls={id} />
      <div className="w-56">
        <Select id={id} value={value} className="h-8 text-xs" aria-label={`${name} 고르기`}
                onChange={(e) => { const s = items.find((x) => x.id === e.target.value) ?? null; setPicked(s); onChange(e.target.value, s) }}>
          <option value="">{items.length ? placeholder : q ? '걸리는 세션 없음' : '고를 세션 없음'}</option>
          {keepPicked && <option value={picked!.id}>{label(picked!)}</option>}
          {groups.map(([task, list]) => (task
            ? <optgroup key={task} label={task}>{list.map((s) => <option key={s.id} value={s.id}>{label(s)}</option>)}</optgroup>
            : list.map((s) => <option key={s.id} value={s.id}>{label(s)}</option>)))}
        </Select>
      </div>
      {total > LIMIT && (
        <span className="inline-flex items-center gap-1 text-[11px] text-muted">
          <button type="button" className="rounded p-0.5 hover:text-fg disabled:opacity-40" disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - LIMIT))} aria-label="앞 쪽 세션"><ChevronLeft size={13} aria-hidden /></button>
          {offset + 1}–{Math.min(offset + LIMIT, total)} / {total}
          <button type="button" className="rounded p-0.5 hover:text-fg disabled:opacity-40" disabled={offset + LIMIT >= total}
                  onClick={() => setOffset(offset + LIMIT)} aria-label="다음 쪽 세션"><ChevronRight size={13} aria-hidden /></button>
        </span>
      )}
      {sessions.isFetching && <Spinner className="text-muted" />}
    </div>
  )
}
