// 세션의 「설계 반복」 — 덱에서 변수 후보 고르기 → 값 격자로 일괄 짓기(deck_variants) → 후보 덱 표(보고 상태) → 고른 후보를 세션으로 올리기
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Layers } from 'lucide-react'
import {
  promoteVariant, sessionJsonFile, submitVariants, variantCandidates, type VariantCandidate,
} from '@/shared/api/endpoints'
import { errorMessage } from '@/shared/api/client'
import type { SessionFile } from '@/shared/api/types'
import { Badge, Button, Card, CardBody, CardHeader, Input, Select, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'

const DECK = /\.(k|key|dyn)$/i
const REPORT = /^variants\/([0-9a-f]{12})\/deck_variants\.json$/
const GRID_MAX = 1000
const STATE_LABEL: Record<string, string> = { built: '지음', existing: '이미 있음', refused: '거절' }
const STATE_TONE: Record<string, string> = { built: 'succeeded', existing: 'default', refused: 'failed' }

type Picked = { row: VariantCandidate; values: string; direction: string }
type VariantReport = { candidates?: { fingerprint: string; values: Record<string, unknown>; state: string; file?: string | null; why?: string | null }[] }

/** 쉼표로 적은 값 — 수로 읽히면 수, 아니면 글(재질 이름 따위). */
function parseValues(text: string): (number | string)[] {
  return text.split(',').map((t) => t.trim()).filter(Boolean).map((t) => (Number.isFinite(Number(t)) ? Number(t) : t))
}

/** 변수마다의 값 목록 → 후보(격자 — 모든 짝). */
function grid(vars: { name: string; values: (number | string)[] }[]): Record<string, number | string>[] {
  let out: Record<string, number | string>[] = [{}]
  for (const v of vars) out = out.flatMap((c) => v.values.map((x) => ({ ...c, [v.name]: x })))
  return out
}

function variableOf(p: Picked): Record<string, unknown> {
  const vals = parseValues(p.values)
  const base: Record<string, unknown> = { name: p.row.name, kind: p.row.kind, target: p.row.target, param: p.row.param }
  if (p.row.param === 'mat') return { ...base, choices: vals }
  const nums = vals.filter((v): v is number => typeof v === 'number')
  if (nums.length) base.bounds = [Math.min(...nums), Math.max(...nums)]
  if (typeof p.row.baseline === 'number') base.baseline = p.row.baseline
  if (p.row.param === 'move') base.direction = p.direction.split(',').map((t) => Number(t.trim()))
  return base
}

function Candidates({ sessionId, fileId, picked, setPicked }: {
  sessionId: string; fileId: number; picked: Record<string, Picked>; setPicked: (p: Record<string, Picked>) => void
}) {
  const [cursor, setCursor] = useState<string | null>(null)
  const [stack, setStack] = useState<(string | null)[]>([])
  const q = useQuery({ queryKey: ['variant-candidates', sessionId, fileId, cursor], queryFn: () => variantCandidates(sessionId, fileId, cursor) })
  if (q.isLoading) return <Spinner />
  if (q.isError) return <QueryError error={q.error} onRetry={() => q.refetch()} what="변수 후보를 불러오지 못했습니다" />
  const page = q.data
  if (!page) return null
  return (
    <div className="space-y-1">
      <div className="text-muted">변수 후보 {page.total}개 — 고르고 값을 쉼표로 적으십시오(재질은 번들 재질 이름 · 옮김은 방향도)</div>
      <table className="w-full text-[11px]">
        <thead><tr className="text-muted text-left"><th /><th className="font-normal">이름</th><th className="font-normal">대상</th><th className="font-normal">지금 값</th><th className="font-normal">값(쉼표)</th></tr></thead>
        <tbody>
          {page.items.map((r) => {
            const p = picked[r.name]
            return (
              <tr key={r.name} className="border-t border-border/50 align-top">
                <td><input type="checkbox" aria-label={`변수 ${r.name} 고르기`} checked={!!p}
                           onChange={(e) => {
                             const next = { ...picked }
                             if (e.target.checked) next[r.name] = { row: r, values: '', direction: '0,0,1' }
                             else delete next[r.name]
                             setPicked(next)
                           }} /></td>
                <td className="font-mono">{r.name}<div className="text-muted">{r.title ?? ''}</div></td>
                <td className="font-mono">{r.target}<div className="text-muted">{r.param}</div></td>
                <td>{r.baseline === null || r.baseline === undefined ? '—' : String(r.baseline)}{r.unit ? ` ${r.unit}` : ''}</td>
                <td>
                  {p && <Input value={p.values} onChange={(e) => setPicked({ ...picked, [r.name]: { ...p, values: e.target.value } })}
                               placeholder={r.param === 'mat' ? 'AL6061, SUS304' : '0.6, 0.8, 1.0'} aria-label={`변수 ${r.name} 값`} className="w-40 text-xs" />}
                  {p && r.param === 'move' && <Input value={p.direction} onChange={(e) => setPicked({ ...picked, [r.name]: { ...p, direction: e.target.value } })}
                                                     aria-label={`변수 ${r.name} 방향`} className="w-28 text-xs mt-1" />}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <div className="flex gap-2">
        <Button size="sm" disabled={!stack.length} onClick={() => { const prev = stack[stack.length - 1] ?? null; setStack(stack.slice(0, -1)); setCursor(prev) }}>앞 쪽</Button>
        <Button size="sm" disabled={!page.next_cursor} onClick={() => { setStack([...stack, cursor]); setCursor(page.next_cursor) }}>다음 쪽</Button>
      </div>
    </div>
  )
}

function Variants({ sessionId, files }: { sessionId: string; files: SessionFile[] }) {
  const qc = useQueryClient()
  const reports = files.filter((f) => REPORT.test(f.filename))
  const variants = files.filter((f) => f.kind === 'variant')
  const rq = useQuery({
    queryKey: ['variant-reports', sessionId, reports.map((r) => `${r.id}:${r.sha256}`).join(',')],
    queryFn: async () => Promise.all(reports.map(async (r) => ({ file: r, rep: await sessionJsonFile<VariantReport>(sessionId, r.id).catch(() => null) }))),
    enabled: reports.length > 0,
  })
  const [done, setDone] = useState<Record<number, string>>({})
  const [err, setErr] = useState<string | null>(null)
  const up = useMutation({
    mutationFn: (fileId: number) => promoteVariant(sessionId, fileId),
    onSuccess: (r, fileId) => { setErr(null); setDone({ ...done, [fileId]: r.session_id }); qc.invalidateQueries({ queryKey: ['lineage', sessionId] }) },
    onError: (e) => setErr(errorMessage(e)),
  })
  if (!variants.length && !reports.length) return null
  // 보고의 후보는 일괄 열쇠 · 값 지문으로 잇는다 — 다른 일괄의 같은 값 지문은 다른 후보다(검토 D1)
  const byFp = new Map<string, { state: string; why?: string | null; values: Record<string, unknown> }>()
  for (const x of rq.data ?? []) {
    const batch = REPORT.exec(x.file.filename)?.[1] ?? ''
    for (const c of x.rep?.candidates ?? []) byFp.set(`${batch}/${c.fingerprint}`, c)
  }
  const refused = [...byFp.entries()].filter(([, c]) => c.state === 'refused')
  return (
    <div className="space-y-1 border-t border-border/60 pt-2">
      <div className="font-medium">후보 덱 {variants.length}개</div>
      <ul className="space-y-0.5">
        {variants.map((f) => {
          const fp = f.filename.replace(/^.*\//, '').replace(DECK, '')
          const batch = f.filename.split('/')[1] ?? ''
          const c = byFp.get(`${batch}/${fp}`)
          return (
            <li key={f.id} className="flex flex-wrap items-center gap-2">
              <span className="font-mono">{batch}/{fp}</span>
              {c && <Badge tone={STATE_TONE[c.state] ?? 'default'}>{STATE_LABEL[c.state] ?? c.state}</Badge>}
              {c && <span className="text-muted font-mono">{Object.entries(c.values).map(([k, v]) => `${k}=${String(v)}`).join(' · ')}</span>}
              {done[f.id]
                ? <Link to={`/sessions/${done[f.id]}`} className="text-primary hover:underline">올린 세션 →</Link>
                : <Button size="sm" disabled={up.isPending} onClick={() => up.mutate(f.id)}>세션으로 올리기</Button>}
            </li>
          )
        })}
      </ul>
      {refused.length > 0 && (
        <div className="text-danger">
          거절한 후보 {refused.length}개 — {refused.slice(0, 5).map(([fp, c]) => `${fp}: ${c.why ?? ''}`).join(' · ')}
        </div>
      )}
      {err && <div role="alert" className="text-danger whitespace-pre-line">{err}</div>}
    </div>
  )
}

export function DesignIterationPanel({ sessionId, files }: { sessionId: string; files: SessionFile[] }) {
  const qc = useQueryClient()
  const decks = files.filter((f) => f.kind === 'input' && DECK.test(f.filename))
  const [deckId, setDeckId] = useState<number | null>(null)
  const deck = decks.find((d) => d.id === deckId) ?? decks[0]
  const [picked, setPicked] = useState<Record<string, Picked>>({})
  const [err, setErr] = useState<string | null>(null)
  const [jobId, setJobId] = useState<string | null>(null)
  // 닫힌 채로 시작한다 — 열 때만 덱의 변수 후보를 읽고 고르기 칸을 그린다(세션 화면을 열 때마다 읽지 않게)
  const [open, setOpen] = useState(false)
  const vars = Object.values(picked).map((p) => ({ name: p.row.name, values: parseValues(p.values) }))
  const size = vars.reduce((n, v) => n * v.values.length, vars.length ? 1 : 0)
  const go = useMutation({
    mutationFn: () => submitVariants(sessionId, {
      model: (deck as SessionFile).filename,
      variables: Object.values(picked).map(variableOf),
      candidates: grid(vars).map((values) => ({ values, source: 'grid' })),
    }),
    onSuccess: (j) => { setErr(null); setJobId(j.id); qc.invalidateQueries({ queryKey: ['session', sessionId] }) },
    onError: (e) => setErr(errorMessage(e)),
  })
  if (!decks.length) return null
  return (
    <Card>
      <CardHeader className="font-medium text-sm flex items-center gap-2"><Layers size={14} className="text-primary" aria-hidden /> 설계 반복</CardHeader>
      <CardBody className="space-y-3 text-xs">
        <div className="text-muted">덱의 변수(셸 두께 · 접촉 마찰 · 재질 · 파트 옮김 · 질량)마다 값을 적으면 값의 격자가 후보가 됩니다. 후보 덱은 이 세션 안에 지어지고
          입력 덱으로 세지 않으며, 고른 후보만 세션이 됩니다.</div>
        {!open && <Button size="sm" onClick={() => setOpen(true)}>설계 반복 열기</Button>}
        {open && <>
        <label className="flex items-center gap-2">기준 덱
          <Select value={deck?.id ?? ''} onChange={(e) => { setDeckId(Number(e.target.value)); setPicked({}) }} className="w-auto text-xs" aria-label="기준 덱">
            {decks.map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}
          </Select>
        </label>
        {deck && <Candidates sessionId={sessionId} fileId={deck.id} picked={picked} setPicked={setPicked} />}
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-muted">고른 변수 {vars.length}개 · 후보 {size}개{size > GRID_MAX ? ` — ${GRID_MAX}개를 넘습니다` : ''}</span>
          <Button size="sm" variant="primary" disabled={!vars.length || !size || size > GRID_MAX || vars.some((v) => !v.values.length) || go.isPending}
                  onClick={() => go.mutate()}>
            {go.isPending ? <Spinner /> : '일괄 짓기'}
          </Button>
          {jobId && <Link to={`/jobs/${jobId}`} className="text-primary hover:underline">작업 보기 →</Link>}
        </div>
        {err && <div role="alert" className="text-danger whitespace-pre-line">{err}</div>}
        </>}
        <Variants sessionId={sessionId} files={files} />
      </CardBody>
    </Card>
  )
}
