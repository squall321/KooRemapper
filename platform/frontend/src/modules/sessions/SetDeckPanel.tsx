// 세션의 「세트 상세」 — 덱에 어느 자리의 상세가 켜졌는지 보이고, 구성과 묶음을 끌어 놓아 원본 덱에서 켠 덱을 짓는다
import { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Boxes, Upload } from 'lucide-react'
import { buildSetDeck, getSetDeck } from '@/shared/api/endpoints'
import { errorMessage } from '@/shared/api/client'
import type { SessionDetail, SetDeckChoices, SetDeckLook, SetDeckNeed, SetDeckRecord, SetDeckSlot } from '@/shared/api/types'
import { Badge, Button, Card, CardBody, CardHeader, FormField, Input, Select, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'

const STATE: Record<SetDeckLook['state'], [string, string]> = {
  none: ['default', '켠 상세 없음'], building: ['running', '짓는 중'], failed: ['failed', '짓지 못함'], off: ['default', '모두 원래 부품'], on: ['succeeded', '상세 켜짐'], mismatch: ['canceled', '기록과 다름'],
}
/** 파트 번호와 이름 — 한 파트에 몸체가 여럿이면 번호는 한 번만 적고 몸체를 모은다 */
const ids = (rows: { pid: number; name?: string | null; body?: string | null }[]) => [...new Set(rows.map((p) => p.pid))].map((pid) => {
  const names = [...new Set(rows.filter((p) => p.pid === pid).map((p) => p.body || p.name).filter(Boolean))].join(', ')
  return names ? `${pid}(${names})` : `${pid}`
}).join(' · ') || '—'
const grams = (v: number | null) => (v == null ? '—' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Number(Math.abs(v).toPrecision(3))} g`)
const numbers = (s: string) => s.split(/[\s,·]+/).filter(Boolean).map(Number)
/** 자리의 이름 — 과제 이름을 뺀 길(rel), 없으면 적힌 그대로, 자리를 모르면 원본에서 빠진 부품 */
const place = (s: SetDeckSlot) => s.rel ?? s.slot ?? s.pids_out.map((p) => p.name || p.pid).join(', ')

function SlotTable({ rows }: { rows: SetDeckSlot[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[13px]" aria-label="켠 상세">
        <thead><tr className="border-b border-border text-left text-xs text-muted">{['자리', '부품 앱의 항목', '모델 수준', '뺀 파트 → 넣은 파트', '질량', '옮긴 이음'].map((h) => <th key={h} className="py-1.5 pr-3 font-medium">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-border">
          {rows.map((s, i) => (
            <tr key={i} className="align-top">
              <td className="break-all py-1.5 pr-3" title={s.slot ?? '세트의 어느 자리인지 적히지 않은 기록입니다'}>{place(s)}</td>
              <td className="py-1.5 pr-3">{s.app} · {s.item} <span className="text-muted">v{s.version}</span>{s.groups.length > 0 && <div className="text-xs text-muted">{s.groups.join(', ')}</div>}</td>
              <td className="py-1.5 pr-3">{s.level}</td>
              <td className="py-1.5 pr-3"><span className="text-muted">{ids(s.pids_out)}</span> → {ids(s.pids_in)}</td>
              <td className="whitespace-nowrap py-1.5 pr-3">{grams(s.mass_delta_g)}</td>
              <td className="py-1.5" title={[...s.contacts, ...s.sets].map((c) => `${c.keyword}${c.id != null ? ` ${c.id}` : ''}${c.title ? ` ${c.title}` : ''}`).join('\n')}>접촉 {s.contacts.length} · 세트 {s.sets.length}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Record({ r }: { r: SetDeckRecord }) {
  const left = [...r.cad_only.map((c) => [c.slot, c.why]), ...r.refit.map((slot) => [slot, '부품이 바뀌어 StepForge 에서 맞추기를 다시 해야 합니다'])]
  return (
    <div className="space-y-2">
      {r.slots.length > 0 && <SlotTable rows={r.slots} />}
      {left.length > 0 && (
        <div className="text-warning" role="status">
          <div className="font-medium">CAD 에서는 켰지만 덱에는 원래 부품으로 남은 자리 {left.length}곳</div>
          <ul className="list-disc pl-4">{left.map(([slot, why]) => <li key={slot} className="break-words">{slot} — {why}</li>)}</ul>
        </div>
      )}
      {r.later.length > 0 && <div className="text-muted">켠 뒤에 거친 작업 — {r.later.map((x) => x.tool).join(' → ')}</div>}
    </div>
  )
}

type Refusal = { error?: string; needs?: SetDeckNeed[]; parts?: { pid: number; name: string }[] }
const refusal = (e: unknown): Refusal => (axios.isAxiosError(e) ? (e.response?.data as { data?: Refusal } | undefined)?.data ?? {} : {})

/** 구성이 말하지 않은 것 — 자리마다 사람이 한 번 고른다 */
function Needs({ needs, parts, value, onChange }: { needs: SetDeckNeed[]; parts: { pid: number; name: string }[]; value: SetDeckChoices; onChange: (v: SetDeckChoices) => void }) {
  const [typed, setTyped] = useState<Record<string, string>>({})
  const put = (slot: string, some: { pids?: number[]; level?: string; alone?: boolean }) => onChange({ ...value, slots: { ...value.slots, [slot]: { ...value.slots[slot], ...some } } })
  const name = (pid: number) => parts.find((p) => p.pid === pid)?.name
  return (
    <div className="space-y-3 rounded-lg border border-edge bg-soft px-3 py-2.5" role="group" aria-label="골라야 할 것">
      <div className="font-medium">골라야 할 것이 있습니다</div>
      {parts.length > 0 && <datalist id="base-parts">{parts.map((p) => <option key={p.pid} value={p.pid}>{p.name}</option>)}</datalist>}
      {needs.map((n) => {
        const label = `${n.slot ?? '원본 덱'}`
        const mine = n.slot ? value.slots[n.slot] ?? {} : {}
        return (
          <div key={`${n.slot}-${n.what}`} className="space-y-1">
            {n.what === 'pids' && (
              <FormField label={`${label} — 원본 덱의 파트 번호`} hint={n.why}>
                <Input list="base-parts" value={typed[n.slot!] ?? ''} placeholder="예 40 또는 40, 41" onChange={(e) => { setTyped({ ...typed, [n.slot!]: e.target.value }); put(n.slot!, { pids: numbers(e.target.value), alone: undefined }) }} />
              </FormField>
            )}
            {n.what === 'pids' && !!mine.pids?.length && <div className="text-xs text-muted">{mine.pids.map((p) => `${p} ${name(p) ?? (parts.length ? '— 원본 덱에 없는 번호' : '')}`).join(' · ')}</div>}
            {n.what === 'level' && (
              <FormField label={`${label} — 모델 수준`} hint={n.why}>
                <Select value={mine.level ?? ''} onChange={(e) => put(n.slot!, { level: e.target.value || undefined })}><option value="">고르십시오</option>{(n.options as string[]).map((o) => <option key={o}>{o}</option>)}</Select>
              </FormField>
            )}
            {n.what === 'alone' && (
              <label className="flex items-start gap-2"><input type="checkbox" className="mt-1" checked={mine.alone === true} onChange={(e) => put(n.slot!, { alone: e.target.checked || undefined })} />
                <span>{label} — 파트 {(mine.pids?.length ? mine.pids : n.pids)?.join(', ')} 번은 이 자리만 씁니다. <span className="text-muted">{n.why}</span></span></label>
            )}
            {n.what === 'deck' && (
              <FormField label="원본 덱" hint={n.why}>
                <Select value={value.deck_file_id ?? ''} onChange={(e) => onChange({ ...value, deck_file_id: Number(e.target.value) || undefined })}>
                  <option value="">고르십시오</option>{(n.options as { file_id: number; filename: string }[]).map((o) => <option key={o.file_id} value={o.file_id}>{o.filename}</option>)}
                </Select>
              </FormField>
            )}
            {n.what === 'deck_units' && (
              <FormField label="원본 덱의 단위" hint={`${n.why}${n.suggest ? ` — ${n.suggest} 로 보입니다` : ''}`}>
                <Select value={value.deck_units ?? ''} onChange={(e) => onChange({ ...value, deck_units: e.target.value || undefined })}><option value="">고르십시오</option>{(n.options as string[]).map((o) => <option key={o}>{o}</option>)}</Select>
              </FormField>
            )}
          </div>
        )
      })}
    </div>
  )
}

const answered = (needs: SetDeckNeed[], v: SetDeckChoices) => needs.every((n) => {
  const mine = n.slot ? v.slots[n.slot] : undefined
  return n.what === 'deck' ? !!v.deck_file_id : n.what === 'deck_units' ? !!v.deck_units
    : n.what === 'pids' ? !!mine?.pids?.length && mine.pids.every((p) => Number.isInteger(p) && p > 0) : n.what === 'level' ? !!mine?.level : mine?.alone === true
})

function BuildForm({ session }: { session: SessionDetail }) {
  const nav = useNavigate()
  const input = useRef<HTMLInputElement>(null)
  const [picked, setPicked] = useState<File[]>([])
  const [choices, setChoices] = useState<SetDeckChoices>({ slots: {} })
  const [asked, setAsked] = useState<SetDeckNeed[]>([])
  const [parts, setParts] = useState<{ pid: number; name: string }[]>([])
  const config = picked.find((f) => /\.json$/i.test(f.name))
  const bundles = picked.filter((f) => /\.zip$/i.test(f.name))
  const go = useMutation({
    mutationFn: () => buildSetDeck(session.id, config as File, bundles, choices),
    onSuccess: (r) => { if (r.state !== 'off') nav(`/sessions/${r.session_id}?tab=revision`) },
    onError: (e) => {
      const got = refusal(e)
      if (got.error !== 'choice_needed' || !got.needs) return
      // 앞서 물은 것도 남긴다 — 번호를 고르면 그 번호를 나눠 쓰는지를 이어 묻는다
      const key = (n: SetDeckNeed) => `${n.slot}-${n.what}`
      setAsked((cur) => [...cur.filter((n) => !got.needs!.some((m) => key(m) === key(n))), ...got.needs!])
      if (got.parts) setParts(got.parts)
    },
  })
  const add = (list: FileList | null) => {
    if (!list) return
    const more = Array.from(list)
    setPicked((cur) => [...cur.filter((f) => !more.some((n) => n.name === f.name || (/\.json$/i.test(n.name) && /\.json$/i.test(f.name)))), ...more])
    setChoices({ slots: {} }); setAsked([]); go.reset()
  }
  const asking = go.isError && refusal(go.error).error === 'choice_needed'
  return (
    <div className="space-y-2">
      <div className="text-muted">StepForge 에서 자리마다 상세를 켜고 끈 구성 파일(JSON)과 켠 자리의 묶음(부품 앱이 낸 zip)을 함께 놓으십시오. 원본 덱에서 켠 자리만 상세로 바꾼 새 세션을 짓습니다. 원본 세션은 바뀌지 않습니다.</div>
      <div
        role="button" tabIndex={0} aria-label="구성과 묶음 고르기" className="cursor-pointer rounded border border-dashed border-border p-3 text-center hover:bg-muted/5"
        onClick={() => input.current?.click()} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') input.current?.click() }}
        onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); add(e.dataTransfer.files) }}
      >
        <Upload size={14} className="mr-1 inline" aria-hidden />
        {picked.length ? `구성 ${config?.name ?? '없음'} · 묶음 ${bundles.length}개` : '여기에 끌어 놓거나 눌러 고르십시오'}
      </div>
      <input ref={input} type="file" multiple accept=".json,.zip" className="hidden" onChange={(e) => { add(e.target.files); e.target.value = '' }} />
      {asked.length > 0 && <Needs needs={asked} parts={parts} value={choices} onChange={setChoices} />}
      <Button size="sm" variant="primary" disabled={!config || go.isPending || (asked.length > 0 && !answered(asked, choices))} onClick={() => go.mutate()}>{go.isPending ? <Spinner /> : <><Boxes size={13} /> 덱 짓기</>}</Button>
      {go.isError && !asking && <div role="alert" className="whitespace-pre-line text-danger">{errorMessage(go.error)}</div>}
      {go.data?.state === 'off' && <div role="status">구성에 켠 자리가 없습니다. <Link to={`/sessions/${go.data.session_id}`} className="text-primary hover:underline">원본 덱</Link>을 그대로 쓰십시오.</div>}
    </div>
  )
}

export function SetDeckPanel({ session }: { session: SessionDetail }) {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ['set-deck', session.id, session.updated_at, session.files?.length ?? 0], queryFn: () => getSetDeck(session.id),
    refetchInterval: (query) => (query.state.data?.state === 'building' ? 3000 : false),
  })
  const d = q.data
  // 다 지어지면 켠 덱과 기록이 세션의 파일로 올라온다 — 화면의 파일 목록도 다시 읽는다
  const landed = !!d?.deck && !session.files?.some((f) => f.id === d.deck!.file_id && f.kind === 'input')
  useEffect(() => {
    if (!landed) return
    qc.invalidateQueries({ queryKey: ['session', session.id] })
    qc.invalidateQueries({ queryKey: ['sessions'] })
  }, [landed, qc, session.id])
  const [open, setOpen] = useState(false)
  const built = d?.state === 'on' || d?.state === 'building' || d?.state === 'mismatch'
  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center gap-2 text-sm font-medium"><Boxes size={14} className="text-primary" aria-hidden /> 세트 상세
        {d && d.state !== 'none' && <Badge tone={STATE[d.state][0]}>{STATE[d.state][1]}</Badge>}
        {d?.record?.config?.name && <span className="font-normal text-muted">{d.record.config.name}</span>}
      </CardHeader>
      <CardBody className="space-y-3 text-[13px]">
        {q.isLoading && <Spinner />}
        {q.isError && <QueryError error={q.error} onRetry={() => q.refetch()} what="켠 상세를 읽지 못했습니다" />}
        {d?.state === 'failed' && <div role="alert" className="whitespace-pre-line text-danger">{d.job?.detail ?? '까닭이 남아 있지 않습니다. 작업 화면의 로그를 보십시오.'}</div>}
        {d?.state === 'mismatch' && <div className="text-warning">기록을 남긴 뒤에 덱이 바뀌었습니다. 이 덱에 무엇이 켜져 있는지 기록으로 말할 수 없습니다. 원본 덱에서 다시 지으십시오.</div>}
        {d?.state === 'off' && <div className="text-muted">원본 덱에서 고친 덱입니다. 켠 자리는 없습니다.</div>}
        {d?.record && <Record r={d.record} />}
        {d?.state === 'on' && session.derived_from && <Link to={`/sessions/${session.id}?tab=compare`} className="font-medium text-primary hover:underline">원본과 무엇이 다른지 보기 →</Link>}
        {d && (built && !open
          ? <div><Button size="sm" onClick={() => setOpen(true)}>다르게 고른 구성으로 다시 짓기</Button></div>
          : <BuildForm session={session} />)}
      </CardBody>
    </Card>
  )
}
