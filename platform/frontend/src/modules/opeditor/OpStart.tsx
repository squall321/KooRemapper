// 아직 오퍼레이션을 고르지 않은 자리 — 이 덱에 권하는 일(개요의 소견 · 빠진 설정이 짚은 op)과 찾기 · 분류별 목록
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Lightbulb, Search } from 'lucide-react'
import { deckOverview } from '@/shared/api/endpoints'
import type { OperationSummary } from '@/shared/api/types'
import { Input } from '@/shared/ui/ui'
import { OpName } from '@/shared/components/OpName'
import { cn } from '@/shared/lib/cn'
import { CAT_LABEL, OP_KO, groupOps } from '@/shared/lib/operations'

const LEVEL = { error: 0, warn: 1, info: 2 }

export function OpStart({ sessionId, deckId, ops, onPick }: { sessionId: string; deckId?: number; ops: OperationSummary[]; onPick: (op: string) => void }) {
  // 개요 탭과 같은 부름 — 이미 본 덱이면 다시 묻지 않는다
  const q = useQuery({ queryKey: ['session', sessionId, 'overview', deckId], queryFn: () => deckOverview(sessionId, deckId!), enabled: deckId != null, staleTime: 60_000, retry: false })
  const [text, setText] = useState('')
  const groups = groupOps(ops)
  const [cat, setCat] = useState<string | null>(null)
  const known = new Set(ops.map((o) => o.name))
  // 고칠 것(오류 · 경고) → 빠진 설정 → 참고. 같은 오퍼레이션은 앞선 까닭 하나만
  const found = [...(q.data?.findings ?? [])].sort((a, b) => LEVEL[a.level] - LEVEL[b.level]).map((f) => ({ op: f.op, why: f.title, last: f.level === 'info' }))
  const missing = (q.data?.ready ?? []).filter((r) => r.state === 'missing').map((r) => ({ op: r.op, why: r.text, last: false }))
  const advice = [...found.filter((x) => !x.last), ...missing, ...found.filter((x) => x.last)]
    .filter((x, i, all) => x.op && known.has(x.op) && all.findIndex((y) => y.op === x.op) === i).slice(0, 4)
  const needle = text.trim().toLowerCase()
  const shown = needle ? ops.filter((o) => `${o.name} ${o.summary} ${OP_KO[o.name] ?? ''}`.toLowerCase().includes(needle)) : groups.find(([c]) => c === (cat ?? groups[0]?.[0]))?.[1] ?? []
  const row = 'group flex w-full items-start gap-2 rounded-md px-2.5 py-2 text-left hover:bg-soft'
  return (
    <div className="space-y-5">
      {advice.length > 0 && (
        <section aria-label="이 덱에 권하는 일">
          <h3 className="mb-1.5 flex items-center gap-1.5 text-[13px] font-semibold"><Lightbulb size={14} className="text-primary" aria-hidden /> 이 덱에 권하는 일</h3>
          <ul className="divide-y divide-border rounded-lg border border-border">
            {advice.map((x) => (
              <li key={x.op}>
                <button type="button" onClick={() => onPick(x.op!)} className={cn(row, 'rounded-none')}>
                  <span className="min-w-0 flex-1"><OpName op={x.op!} className="block text-sm font-medium" /><span className="mt-0.5 block text-[13px] text-muted">{x.why}</span></span>
                  <ArrowRight size={15} className="mt-1 shrink-0 text-muted group-hover:text-primary" aria-hidden />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section aria-label="오퍼레이션 찾기" className="space-y-2.5">
        <div className="relative">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden />
          <Input type="search" className="pl-9" aria-label="오퍼레이션 찾기" placeholder="하려는 일로 찾기 — 재료, 굽힘, 접촉, 메시…" value={text} onChange={(e) => setText(e.target.value)} />
        </div>
        {!needle && (
          <div role="group" aria-label="분류" className="flex flex-wrap gap-1.5">
            {groups.map(([c, list], i) => {
              const on = c === cat || (cat === null && i === 0)
              return <button key={c} type="button" aria-pressed={on} onClick={() => setCat(c)} className={cn('rounded-full border px-2.5 py-1 text-[13px]', on ? 'border-primary/40 bg-primary/10 text-primary' : 'border-border text-muted hover:text-fg')}>{CAT_LABEL[c] ?? c} <span className="tabular-nums">{list.length}</span></button>
            })}
          </div>
        )}
        {shown.length ? (
          <ul className="grid gap-x-2 sm:grid-cols-2">
            {shown.map((o) => <li key={o.name}><button type="button" onClick={() => onPick(o.name)} className={row}><OpName op={o.name} summary={o.summary} className="text-sm" /></button></li>)}
          </ul>
        ) : <p className="px-2.5 py-2 text-sm text-muted">「{text.trim()}」 에 걸리는 오퍼레이션이 없습니다.</p>}
      </section>
    </div>
  )
}
