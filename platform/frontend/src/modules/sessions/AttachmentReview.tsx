// 「개정 따라가기」 안의 부착 검토 — 이웃이 바뀌었는데 그대로 둔 부품을 보이고, 안을 짓고 견주고, 쓸 덱과 까닭을 적는다
import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { attachmentFaces, attachmentReview, buildMoved, chooseAttachment, type AttachmentReviewData, type AttachmentRow, type TiedFaces } from '@/shared/api/attachment'
import { errorMessage } from '@/shared/api/client'
import { QueryError } from '@/shared/components/QueryError'
import { fmtDate } from '@/shared/lib/cn'
import { Badge, Button, Input, Select, Spinner, Textarea } from '@/shared/ui/ui'
import { TiedComparison, shiftText } from './TiedComparison'

const BUSY = ['queued', 'running']
const DID: Record<string, string> = { morph: '모양이 바뀜', remesh: '메시를 다시 지음', delete: '지워짐' }
type Neighbour = AttachmentRow['with'][number]
const did = (w: Neighbour) => (w.action !== 'transform' ? DID[w.action ?? ''] ?? '바뀜'
  : [shiftText(w.translation) && `${shiftText(w.translation)} mm 옮겨 감`, w.rotation_deg && `${Number(w.rotation_deg.toPrecision(4))}° 돎`].filter(Boolean).join(' · ') || '옮겨 감')

function Asked({ d }: { d: AttachmentReviewData }) {
  return (
    <ul className="list-disc space-y-0.5 pl-4" aria-label="정할 부착">
      {d.rows.map((r) => <li key={r.pid}><b>PID {r.pid}</b> {r.name} — 그대로 두었습니다. 닿은 이웃 {r.with.map((w) => `PID ${w.pid}${w.name ? ` ${w.name}` : ''}(${did(w)})`).join(' · ')}</li>)}
      {d.inherited.map((r) => (
        <li key={`${r.session_id}-${r.pid}`}>
          <b>PID {r.pid}</b> ↔ {r.with.map((p) => `PID ${p}`).join(' · ')} — 앞 덱에서 정하지 않고 넘어왔습니다{r.session_id && <> · <Link to={`/sessions/${r.session_id}?tab=revision#attachment`} className="text-primary hover:underline">그 세션 보기</Link></>}
        </li>
      ))}
    </ul>
  )
}

/** 쓸 덱과 까닭 — 덱이 선 안만 고를 수 있다. */
function Choose({ d, done }: { d: AttachmentReviewData; done: () => void }) {
  const [pick, setPick] = useState('')
  const [note, setNote] = useState('')
  const to = d.candidates.find((c) => c.session_id === pick)
  const twice = (label: string) => d.candidates.filter((c) => c.label === label).length > 1        // 계획이 다시 와 같은 꼴의 안이 여럿이면 세션 이름으로 가른다
  const go = useMutation({ mutationFn: () => chooseAttachment(pick, to!.deck!.sha256, note.trim()), onSuccess: () => { setPick(''); setNote('') }, onSettled: done })
  return (
    <fieldset className="space-y-2" disabled={go.isPending}>
      <legend className="mb-1 font-medium">쓸 덱</legend>
      {d.candidates.map((c) => (
        <div key={c.session_id} className="rounded border border-border px-2 py-1.5">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <label className="flex items-center gap-1.5">
              {d.can_choose && <input type="radio" name={`attachment-${d.session_id}`} checked={pick === c.session_id} disabled={!c.deck} onChange={() => setPick(c.session_id)} />}
              <span className="font-medium">{c.label}</span>
            </label>
            {c.chosen && <Badge tone="succeeded">정한 덱</Badge>}
            {BUSY.includes(c.job?.state ?? '') && <Badge tone="running">덱을 짓는 중</Badge>}
            {c.job?.state === 'failed' && <Badge tone="failed">덱을 짓지 못함</Badge>}
            {c.session_id === d.session_id ? <span className="text-muted">이 세션</span> : <Link to={`/sessions/${c.session_id}?tab=revision#attachment`} title={c.name} className="text-primary hover:underline">{twice(c.label) ? c.name : '세션 열기'}</Link>}
            {c.deck && <span className="mono text-muted" title={c.deck.sha256}>{c.deck.sha256.slice(0, 12)}</span>}
          </div>
          {d.can_choose && !c.deck && !BUSY.includes(c.job?.state ?? '') && (
            <div className="text-warning">{c.decks > 1 ? `입력 덱이 ${c.decks}개라 고를 수 없습니다. 자동 해석은 덱이 하나인 세션만 냅니다. 쓰지 않는 덱을 파일 탭에서 지우십시오.` : '아직 덱이 없어 고를 수 없습니다.'}</div>
          )}
          {c.stay.length > 0 && c.moves.length > 0 && <div className="text-warning">그대로 둔 부품이 남아 있습니다 — {c.stay.map((p) => `PID ${p}`).join(' · ')}</div>}
          {c.job?.detail && <div className="break-words text-danger">{c.job.detail}</div>}
          {c.review && <div className="whitespace-pre-wrap break-words text-muted">{c.review.stale ? '정한 뒤 덱이 바뀌어 다시 정해야 합니다 — ' : ''}「{c.review.note}」 {fmtDate(c.review.at)}</div>}
        </div>
      ))}
      {d.can_choose ? (
        <>
          <Textarea rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} aria-label="이 덱을 쓰는 까닭" placeholder="이 덱을 쓰는 까닭(500자까지)" className="text-xs" />
          <Button type="button" size="sm" variant="primary" disabled={!to || !note.trim()} onClick={() => go.mutate()}>{go.isPending ? <Spinner /> : '이 덱으로 정하기'}</Button>
          <div className="text-muted">정한 덱만 자동 해석에 나갑니다. 덱이 바뀌면 다시 정해야 합니다.</div>
          {go.isError && <div role="alert" className="text-danger">{errorMessage(go.error)}</div>}
        </>
      ) : <div className="text-muted">쓸 덱은 세션 주인이 정합니다.</div>}
    </fieldset>
  )
}

/** 그대로 둔 부품을 옮긴 안을 새 세션으로 짓는다 — 이웃의 이동을 따라가거나 제자리에서, 준 거리만큼 더. */
function Build({ d, faces, done }: { d: AttachmentReviewData; faces?: TiedFaces; done: () => void }) {
  const leaders = (pid: number) => d.rows.find((r) => r.pid === pid)!.with.filter((w) => w.action === 'transform')
  const [pid, setPid] = useState(d.rows[0].pid)
  const [leader, setLeader] = useState<number | null>(leaders(pid)[0]?.pid ?? null)
  const [offset, setOffset] = useState(['', '', ''])
  const move = offset.map(Number)
  const go = useMutation({ mutationFn: () => buildMoved(d.session_id, { pid, leader, offset_mm: move }), onSettled: done })
  const better = faces?.pid === pid ? faces.preview : null
  return (
    <details>
      <summary className="cursor-pointer font-medium">옮긴 안 짓기</summary>
      <div className="mt-2 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex max-w-full items-center gap-1">옮길 부품
            <Select value={pid} onChange={(e) => { const p = Number(e.target.value); setPid(p); setLeader(leaders(p)[0]?.pid ?? null) }} className="w-auto min-w-0 max-w-full text-xs">
              {d.rows.map((r) => <option key={r.pid} value={r.pid}>PID {r.pid}</option>)}
            </Select>
          </label>
          <label className="flex max-w-full items-center gap-1">따라갈 이웃
            <Select value={leader ?? ''} onChange={(e) => setLeader(e.target.value ? Number(e.target.value) : null)} className="w-auto min-w-0 max-w-full text-xs">
              {leaders(pid).map((w) => <option key={w.pid} value={w.pid}>PID {w.pid} ({did(w)})</option>)}
              <option value="">제자리에서</option>
            </Select>
          </label>
          <span className="flex flex-wrap items-center gap-1">더 옮길 거리(mm)
            {offset.map((v, i) => <Input key={i} type="number" step="any" min={-1000} max={1000} value={v} placeholder={'XYZ'[i]} aria-label={`${'XYZ'[i]} 로 더 옮길 거리(mm)`} className="h-8 w-20 px-2 text-xs" onChange={(e) => setOffset(offset.map((o, k) => (k === i ? e.target.value : o)))} />)}
          </span>
          {better?.suggestion && (
            <Button type="button" size="sm" onClick={() => { setLeader(better.leader); setOffset(better.suggestion!.offset_mm.map((v) => (v ? String(v) : ''))) }}>찾은 자리 넣기 — {shiftText(better.suggestion.offset_mm)}</Button>
          )}
        </div>
        <Button type="button" size="sm" disabled={go.isPending || (leader === null && !move.some(Boolean))} onClick={() => go.mutate()}>{go.isPending ? <Spinner /> : '옮긴 안 짓기'}</Button>
        <div className="text-muted">새 세션에 짓습니다. 이 덱과 앞 세션은 바뀌지 않고, 고르기 전에는 자동 해석에 나가지 않습니다. 좌표만 옮기며 재료 축 · 초기 응력은 돌리지 않습니다.</div>
        {go.data && <div role="status">{go.data.created ? '옮긴 안을 짓고 있습니다' : '같은 이동으로 지은 안이 이미 있습니다'} — <Link to={`/sessions/${go.data.session_id}?tab=revision#attachment`} className="text-primary hover:underline">그 세션 보기</Link></div>}
        {go.isError && <div role="alert" className="text-danger">{errorMessage(go.error)}</div>}
      </div>
    </details>
  )
}

/** 검토할 것이 없는 세션에서는 아무것도 그리지 않는다. */
export function AttachmentReview({ sessionId }: { sessionId: string }) {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ['attachment-review', sessionId], queryFn: () => attachmentReview(sessionId),
    refetchInterval: (x) => (x.state.data?.candidates.some((c) => BUSY.includes(c.job?.state ?? '')) ? 3000 : false),
  })
  const d = q.data
  const asked = !!d && d.status !== 'none'
  // 주소의 #attachment(자동 파이프라인 「고칠 곳」 링크)면 여기로 내려온다
  const box = useRef<HTMLElement>(null)
  const { hash } = useLocation()
  useEffect(() => { if (asked && hash === '#attachment') box.current?.scrollIntoView({ block: 'start' }) }, [asked, hash])

  const moves = d?.candidates.find((c) => c.session_id === sessionId)?.moves ?? []
  const pairs = [...(d?.rows ?? []).flatMap((r) => r.with.map((w) => [r.pid, w.pid])), ...moves.flatMap((m) => m.with.map((l) => [m.pid, l]))]
  const [at, setAt] = useState(0)
  const [measure, setMeasure] = useState(false)
  const pair = pairs[at] ?? pairs[0]
  const faces = useQuery({
    queryKey: ['attachment-faces', sessionId, pair, d?.candidates.map((c) => c.deck?.sha256)], queryFn: () => attachmentFaces(sessionId, pair[0], pair[1]),
    enabled: measure && !!pair, retry: false, staleTime: Infinity, refetchOnWindowFocus: false, placeholderData: (prev) => prev,
  })
  const done = () => { qc.invalidateQueries({ queryKey: ['attachment-review'] }); qc.invalidateQueries({ queryKey: ['lineage'] }) }

  if (q.isError) return <QueryError error={q.error} onRetry={() => q.refetch()} what="부착 검토를 불러오지 못했습니다" />
  if (!d || !asked) return null
  const chosen = d.candidates.find((c) => c.chosen)
  const here = chosen?.session_id === sessionId
  return (
    <section ref={box} aria-label="부착 검토" className="scroll-mt-4 space-y-3 break-keep rounded-md border border-border bg-bg p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium">부착 검토</span>
        <Badge tone={here ? 'succeeded' : chosen ? 'default' : 'canceled'}>{here ? '이 덱으로 정함' : chosen ? '다른 안으로 정함' : '정할 것이 남음'}</Badge>
      </div>
      <div>
        {here ? '이 덱을 쓰기로 정했습니다.' : chosen ? '다른 안을 쓰기로 정했습니다. 이 세션의 덱은 자동 해석에 나가지 않습니다.'
          : '닿은 이웃이 바뀌었는데 그대로 둔 부품이 있습니다. 함께 옮길지 정하지 않으면 이 덱은 자동 해석에 나가지 않습니다.'}
      </div>
      <Asked d={d} />
      {d.unread && <div className="text-warning">이월 계획을 읽지 못해 남은 것을 다 보이지 못합니다. 덱을 직접 확인한 뒤 정하십시오.</div>}
      {pair && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            {pairs.length > 1 && (
              <Select value={at} onChange={(e) => setAt(Number(e.target.value))} aria-label="견줄 두 부품" className="w-auto text-xs">
                {pairs.map(([a, b], i) => <option key={`${a}-${b}`} value={i}>PID {a} ↔ PID {b}</option>)}
              </Select>
            )}
            {!measure && <Button type="button" size="sm" onClick={() => setMeasure(true)}>묶일 자리 견주기</Button>}
            {faces.isFetching && <span className="flex items-center gap-1 text-muted"><Spinner className="h-3 w-3" /> 덱을 읽고 있습니다</span>}
          </div>
          {faces.isError && <QueryError error={faces.error} onRetry={() => faces.refetch()} what="묶일 자리를 견주지 못했습니다" />}
          {faces.data && <div className={faces.isFetching ? 'opacity-60' : undefined}><TiedComparison data={faces.data} candidates={d.candidates} /></div>}
        </div>
      )}
      <Choose d={d} done={done} />
      {d.can_choose && d.rows.length > 0 && <Build d={d} faces={faces.data} done={done} />}
    </section>
  )
}
