// 세션의 「덱 비교」 — 이 세션의 덱을 원본 세션(계보) · 이 세션의 다른 파일 · 다른 세션의 덱과 견준다(합계 · 점검 줄 · 파트 · 접촉)
import { useState } from 'react'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { GitCompare } from 'lucide-react'
import { deckCompare, getSession, type DeckPick } from '@/shared/api/endpoints'
import type { DeckCompareResult, DeckContact, DeckContactMove, DeckPart, SessionDetail, SessionFile, SetSlotPick } from '@/shared/api/types'
import { Badge, Card, CardBody, CardHeader, FormField, Select, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'
import { SessionPicker } from './SessionPicker'
import { firstDeck, isDeck, topDecks } from './decks'

const DASH = '—'
const VERDICT: Record<DeckCompareResult['verdict'], [string, string]> = {
  ok: ['succeeded', '걸린 것 없음'], check: ['canceled', '확인할 것 있음'], broken: ['failed', '덱이 온전하지 않음'],
}
const plane = (v: number) => (v === 0 ? 'CNTCO 대로' : v === 1 ? '기준면' : String(v))
const LEVEL: Record<string, [string, string]> = { error: ['failed', '오류'], warn: ['canceled', '경고'], info: ['default', '참고'] }
const FIELD: Record<string, string> = {
  title: '제목', type: '요소 종류', elements: '요소', nodes: '절점', thickness: '두께', mass: '질량', material: '재질', density: '밀도', modulus: '탄성계수', poisson: '푸아송비', yield: '항복응력', bbox: '자리', angle: '재질 각', name: '재질 이름', layer_order: '층 차례',
}
// 층과 재질 카드의 칸 — layer.2.modulus · layer.2.card.1.3 · material_card.2.1(카드 번호 · 칸 번호)
const field = (k: string): string => {
  const cell = (at: string) => at.replace(/^(\d+)\.(\d+)$/, '재질 카드 $1 의 $2째 칸')
  const layer = /^layer\.(\d+)\.(.+)$/.exec(k)
  if (layer) return `층 ${layer[1]} ${layer[2].startsWith('card.') ? cell(layer[2].slice(5)) : FIELD[layer[2]] ?? layer[2]}`
  return k.startsWith('material_card.') ? cell(k.slice(14)) : FIELD[k] ?? k
}

const num = (v: unknown): string => (typeof v !== 'number' ? (v == null || v === '' ? DASH : String(v))
  : Number.isInteger(v) && Math.abs(v) < 1e9 ? v.toLocaleString() : Math.abs(v) < 1e-3 ? v.toExponential(3) : Number(v.toPrecision(4)).toString())
const pids = (list: number[], total: number) => (list.length ? list.join(' · ') + (total > list.length ? ` 외 ${total - list.length}개` : '') : DASH)

function Totals({ r }: { r: DeckCompareResult }) {
  const t = r.totals
  if (!t) return null
  // 두 덱의 밀도가 한 단위로 읽히면 서버가 g · mm 로도 준다
  const mass = (label: string, m: { mass: number[]; mass_g?: number[] | null }, partial: boolean): [string, number[]] => {
    const note = [m.mass_g && 'g', partial && '잰 파트만'].filter(Boolean).join(' · ')
    return [note ? `${label}(${note})` : label, m.mass_g ?? m.mass]
  }
  const rows: [string, (number | null)[]][] = [['절점', t.nodes], ['요소', t.elements], ['파트', t.parts],
    ...(t.contacts ? [['접촉', t.contacts] as [string, number[]]] : []), mass('질량', t, t.mass_unknown.some(Boolean)),
    ...(['X', 'Y', 'Z'].map((n, k) => [`크기 ${n}${t.size_mm ? '(mm)' : ''}`, (t.size_mm ?? t.size).map((s) => s?.[k] ?? null)] as [string, (number | null)[]]))]
  if (r.replaced) rows.push(mass('바꾼 자리의 질량', r.replaced, r.replaced.mass_unknown.some((u) => u.length > 0)))
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="text-xs text-muted border-b border-border">
          <th className="text-left font-medium py-1.5">항목</th><th className="text-right font-medium py-1.5">기준</th>
          <th className="text-right font-medium py-1.5">대상</th><th className="text-right font-medium py-1.5 w-40">차이</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-border">
        {rows.map(([label, [a, b]]) => {
          // 보이는 글자가 같으면 차이도 없는 것으로 적는다
          const same = a == null || b == null || num(a) === num(b)
          return (
            <tr key={label}>
              <td className="py-1.5 text-muted">{label}</td>
              <td className="py-1.5 text-right mono">{num(a)}</td><td className="py-1.5 text-right mono">{num(b)}</td>
              <td className={`py-1.5 text-right mono ${same ? 'text-muted' : ''}`}>{same ? DASH : `${b! > a! ? '+' : '−'}${num(Math.abs(b! - a!))}${label.includes('질량') && a ? ` (${b! > a ? '+' : '−'}${Math.abs((b! / a - 1) * 100).toFixed(1)}%)` : ''}`}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

function More({ total, shown }: { total: number; shown: number }) {
  return total > shown ? <div className="text-muted">나머지 {(total - shown).toLocaleString()}개는 줄였습니다.</div> : null
}

function Fold({ title, total, children }: { title: string; total: number; children: React.ReactNode }) {
  if (!total) return null
  return (
    <details>
      <summary className="cursor-pointer select-none">{title} {total.toLocaleString()}개</summary>
      <div className="mt-1 pl-3 overflow-x-auto">{children}</div>
    </details>
  )
}

function Parts({ items, total }: { items: DeckPart[]; total: number }) {
  const inGrams = items.some((p) => p.mass_g != null)
  return (
    <>
      <table className="w-full text-[11px]">
        <thead><tr className="text-muted text-left">{['PID', '제목', '종류', '요소', '두께', inGrams ? '질량(g)' : '질량', '재질'].map((h) => <th key={h} className="font-normal pr-2">{h}</th>)}</tr></thead>
        <tbody>
          {items.map((p) => (
            <tr key={p.pid} className="border-t border-border/50">
              <td className="font-mono pr-2">{p.pid}</td><td className="pr-2 break-all">{p.title || DASH}</td><td className="pr-2">{p.type ?? DASH}</td>
              <td className="font-mono pr-2">{num(p.elements)}</td><td className="font-mono pr-2">{num(p.thickness)}</td><td className="font-mono pr-2">{num(inGrams ? p.mass_g : p.mass)}</td><td className="font-mono break-all">{p.material ?? DASH}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <More total={total} shown={items.length} />
    </>
  )
}

const contactName = (c: { id: number | null; type: string; title: string }) => <><span className="font-mono">{c.id ?? DASH}</span> {c.title || c.type}</>

function Contacts({ items, total }: { items: DeckContact[]; total: number }) {
  return (
    <>
      <ul className="space-y-0.5 text-[11px]">
        {items.map((c, i) => <li key={i}>{contactName(c)} <span className="text-muted">— slave {pids(c.slave, c.slave_total)} / master {pids(c.master, c.master_total)}</span></li>)}
      </ul>
      <More total={total} shown={items.length} />
    </>
  )
}

function Move({ side, m }: { side: string; m?: DeckContactMove }) {
  if (!m) return null
  return <span className="text-muted"> · {side}{m.removed_total > 0 && ` − ${pids(m.removed, m.removed_total)}`}{m.added_total > 0 && ` + ${pids(m.added, m.added_total)}`}</span>
}

const pick = (p: SetSlotPick | null) => (p ? `${p.app} · ${p.item} v${p.version} · ${p.level}${p.groups.length ? ` (${p.groups.join(', ')})` : ''}` : '원래 부품')

/** 자리마다 두 덱이 고른 상세 — 다른 자리가 먼저 */
function Slots({ s }: { s: NonNullable<DeckCompareResult['set']> }) {
  if (!s.slots.length) return null
  return (
    <div className="space-y-1">
      <div className="font-medium">세트 상세 <span className="font-normal text-muted">— 자리 {s.slots.length}곳 가운데 {s.slots.filter((x) => !x.same).length}곳이 다름{s.same_base === false && ' · 두 덱의 원본이 다릅니다'}</span></div>
      <table className="w-full text-[11px]" aria-label="자리마다 켠 상세">
        <thead><tr className="text-left text-muted">{['자리', '기준', '대상'].map((h) => <th key={h} className="pr-2 font-normal">{h}</th>)}</tr></thead>
        <tbody>
          {[...s.slots].sort((x, y) => Number(x.same) - Number(y.same)).map((x, i) => (
            <tr key={i} className={`border-t border-border/50 ${x.same ? 'text-muted' : ''}`}><td className="pr-2 break-all">{x.slot ?? x.replaced.join(', ')}</td><td className="pr-2 break-words">{pick(x.a)}</td><td className="break-words">{x.same ? '같음' : pick(x.b)}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Result({ r }: { r: DeckCompareResult }) {
  const [tone, label] = VERDICT[r.verdict]
  return (
    <div className="space-y-3 text-xs">
      <div className="flex flex-wrap items-start gap-2" aria-live="polite"><Badge tone={tone}>{label}</Badge><span className="flex-1 min-w-48">{r.summary}</span></div>
      {r.checks.length > 0 && (
        <ul className="space-y-1" aria-label="점검 줄">
          {r.checks.map((c, i) => (
            <li key={i} className="flex items-start gap-2"><Badge tone={LEVEL[c.level]?.[0]} className="shrink-0">{LEVEL[c.level]?.[1] ?? c.level}</Badge><span className="break-words min-w-0">{c.message}</span></li>
          ))}
        </ul>
      )}
      <Totals r={r} />
      {r.set && <Slots s={r.set} />}
      {r.parts && (
        <div className="space-y-1">
          <div className="font-medium">파트 <span className="font-normal text-muted">— 그대로 {r.parts.same.toLocaleString()}개</span></div>
          <Fold title="없어진 파트" total={r.parts.removed.total}><Parts {...r.parts.removed} /></Fold>
          <Fold title="새로 생긴 파트" total={r.parts.added.total}><Parts {...r.parts.added} /></Fold>
          <Fold title="바뀐 파트" total={r.parts.changed.total}>
            <ul className="space-y-0.5 text-[11px]">
              {r.parts.changed.items.map((p) => (
                <li key={p.pid}><span className="font-mono">{p.pid}</span>{p.pid_a != null && <span className="text-muted"> (기준에서는 {p.pid_a})</span>} {p.title}
                  <span className="text-muted"> — {Object.entries(p.changes).map(([k, [x, y]]) => (k === 'bbox' ? '자리가 바뀜' : k === 'more_cells' ? `다른 칸 ${num(y)}곳 더` : `${field(k)} ${num(x)} → ${num(y)}`)).join(' · ')}</span></li>
              ))}
            </ul>
            <More total={r.parts.changed.total} shown={r.parts.changed.items.length} />
          </Fold>
        </div>
      )}
      {r.contacts && (
        <div className="space-y-1">
          <div className="font-medium">접촉 <span className="font-normal text-muted">— 그대로 {r.contacts.same.toLocaleString()}개</span></div>
          <Fold title="없어진 접촉" total={r.contacts.removed.total}><Contacts {...r.contacts.removed} /></Fold>
          <Fold title="새로 생긴 접촉" total={r.contacts.added.total}><Contacts {...r.contacts.added} /></Fold>
          <Fold title="바뀐 접촉" total={r.contacts.changed.total}>
            <ul className="space-y-0.5 text-[11px]">
              {r.contacts.changed.items.map((c, i) => (
                <li key={i}>{contactName(c)} {c.follows != null && <Badge tone={c.follows ? 'succeeded' : 'canceled'}>{c.follows ? '바꾼 파트를 따라감' : '남은 파트까지 바뀜'}</Badge>}
                  {c.friction && <span className="ml-1">마찰 {num(c.friction[0])} → {num(c.friction[1])}</span>}
                  {c.shloff && <span className="ml-1" title="선택 카드 G 의 SHLOFF — 0 이면 *CONTROL_SHELL 의 CNTCO 를 따릅니다">셸 접촉면 {plane(c.shloff[0])} → {plane(c.shloff[1])}</span>}
                  {c.area && <span className="ml-1">맞붙는 넓이(어림) {num(c.area[0])} → {num(c.area[1])}</span>}
                  {c.renamed && <span className="ml-1">이름 {c.renamed[0] || DASH} → {c.renamed[1] || DASH}</span>}
                  <Move side="slave" m={c.slave} /><Move side="master" m={c.master} /></li>
              ))}
            </ul>
            <More total={r.contacts.changed.total} shown={r.contacts.changed.items.length} />
          </Fold>
        </div>
      )}
      <div className="text-muted">(g) · (mm) 를 적은 값 말고는 덱 단위 그대로이고, 파트는 요소가 있는 것만 셉니다. 올릴 때 잰 표를 견준 것이라 곡선의 값, 접촉의 마찰 말고 나머지 칸, 섹션의 옵션, 셸의 법선, 빔 · 스프링 · 집중 질량의 값, 묶는 접촉의 간격은 보지 않습니다.</div>
    </div>
  )
}

type Base = 'source' | 'here' | 'other'
/** 고장이 아니라 고를 것이 남았다는 답(422) */
const unpaired = (e: unknown) => axios.isAxiosError(e) && e.response?.status === 422

export function ComparePanel({ session, files }: { session: SessionDetail; files: SessionFile[] }) {
  const source = session.derived_from?.session_id
  const known = session.main_deck?.file_id
  const decks = files.filter((f) => isDeck(f, known))
  const tops = topDecks(files, known)
  const main = known ?? tops[0]?.id ?? decks[0]?.id
  const [picked, setBase] = useState<Base>(source ? 'source' : tops.length > 1 ? 'here' : 'other')
  // 파일을 지워 덱이 하나만 남으면 「이 세션의 다른 파일」 은 고를 수 없다
  const base: Base = picked === 'here' && decks.length < 2 ? (source ? 'source' : 'other') : picked
  const [other, setOther] = useState('')
  const [aPick, setA] = useState<number | null>(null)
  const [bPick, setB] = useState<number | null>(null)

  // 이 세션 안에서 견줄 때는 주 덱이 기준이고 가장 나중 덱이 대상이다
  const newest = [...tops, ...decks].filter((f) => f.id !== main).sort((x, y) => Number(tops.includes(y)) - Number(tops.includes(x)) || y.id - x.id)[0]?.id
  // 주 덱 후보가 여럿인 세션을 원본과 견줄 때는 비워 보낸다 — 서버가 원본의 주 덱과 이름이 같은 것을 고른다
  const bId = (decks.some((f) => f.id === bPick) ? bPick : null) ?? (base === 'here' ? newest : base === 'source' ? known : main) ?? null
  const guess = firstDeck(session).file?.id
  const baseId = base === 'source' ? source : base === 'other' ? other : session.id
  // 다른 세션의 덱을 고르게 그 세션의 파일들을 읽는다(이 세션이면 가진 것을 쓴다)
  const far = useQuery({ queryKey: ['session', baseId], queryFn: () => getSession(baseId!), enabled: base !== 'here' && !!baseId, retry: false })
  const baseDecks = base === 'here' ? decks.filter((f) => f.id !== bId) : (far.data?.files ?? []).filter((f) => isDeck(f, far.data?.main_deck?.file_id))
  // 원본 세션이면 서버가 가져간 파일을 찾는다 — 사람이 고르기 전에는 비워 보낸다
  const aId = aPick !== null && baseDecks.some((f) => f.id === aPick) ? aPick : base === 'here' ? (baseDecks.find((f) => f.id === main) ?? baseDecks[0])?.id ?? null : null
  const a: DeckPick | undefined = !baseId || (base === 'source' && aId === null) ? undefined : { session_id: baseId, ...(aId !== null ? { file_id: aId } : {}) }
  const ready = decks.length > 0 && !!baseId && (base === 'source' || bId !== null) && (base !== 'here' || aId !== null)
  const q = useQuery({
    queryKey: ['deck-compare', session.id, bId, base, baseId, aId, session.updated_at, files.length],
    queryFn: async () => {
      const ask = (fileId: number | null) => deckCompare({ a, b: { session_id: session.id, ...(fileId !== null ? { file_id: fileId } : {}) } })
      try { return await ask(bId) } catch (e) {
        // 양쪽 다 덱이 여럿이라 짝을 못 정했다 — 개요가 먼저 보이는 덱으로 한 번 더 묻는다
        if (bId !== null || guess === undefined || !unpaired(e)) throw e
        return ask(guess)
      }
    },
    enabled: ready, retry: false,
  })

  return (
    <Card>
      <CardHeader className="font-medium text-sm flex items-center gap-2"><GitCompare size={14} className="text-primary" aria-hidden /> 덱 비교</CardHeader>
      <CardBody className="space-y-3">
        {!decks.length ? <div className="text-xs text-muted">견줄 덱이 없습니다. 요소가 있는 K파일을 올리면 견줄 수 있습니다.</div> : (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <FormField label="기준">
                <Select value={base} onChange={(e) => { setBase(e.target.value as Base); setA(null) }}>
                  {source && <option value="source">원본 세션</option>}
                  {decks.length > 1 && <option value="here">이 세션의 다른 파일</option>}
                  <option value="other">다른 세션</option>
                </Select>
              </FormField>
              <FormField label="대상(이 세션의 덱)">
                <Select value={bId ?? q.data?.b.file_id ?? ''} onChange={(e) => { setB(Number(e.target.value) || null); setA(null) }}>
                  {bId === null && !q.data && <option value="">덱을 고르십시오</option>}
                  {decks.map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
                </Select>
              </FormField>
              {base === 'other' && <div className="sm:col-span-2"><SessionPicker exclude={session.id} value={other} onChange={(v) => { setOther(v); setA(null) }} placeholder="견줄 세션…" label="견줄 세션" /></div>}
              {baseId && baseDecks.length > 0 && (
                <FormField label="기준 덱">
                  <Select value={aId ?? q.data?.a.file_id ?? ''} onChange={(e) => setA(Number(e.target.value) || null)}>
                    {aId === null && !q.data && <option value="">주 덱</option>}
                    {baseDecks.map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
                  </Select>
                </FormField>
              )}
              {base !== 'here' && far.data && <div className="text-xs self-end pb-2 truncate"><Link to={`/sessions/${far.data.id}`} className="text-primary hover:underline">{far.data.name}</Link></div>}
            </div>
            {!ready && <div className="text-xs text-muted">{base === 'other' ? '견줄 세션을 고르십시오.' : '견줄 덱이 하나 더 있어야 합니다.'}</div>}
            {q.isLoading && <Spinner />}
            {/* 422 는 고장이 아니라 고를 것이 남은 것이다 */}
            {q.isError && (unpaired(q.error)
              ? <div className="rounded-lg border border-edge bg-soft px-3 py-2.5 text-[13px]" role="status">
                  {baseDecks.length ? `덱이 여럿이라 견줄 짝을 저절로 정하지 못했습니다 — 위에서 ${bId === null ? '대상 덱' : '기준 덱'}을 고르십시오.` : '기준 세션에 견줄 덱이 없습니다 — 기준을 다른 세션으로 바꾸십시오.'}
                </div>
              : <QueryError error={q.error} onRetry={() => q.refetch()} what="덱을 견주지 못했습니다" />)}
            {q.data && bId === null && tops.length > 1 && <div className="text-xs text-muted">덱이 여럿이라 「{q.data.b.filename}」 을 원본의 「{q.data.a.filename}」 과 견주었습니다. 다른 덱은 위에서 고르십시오.</div>}
            {q.data && <Result r={q.data} />}
          </>
        )}
      </CardBody>
    </Card>
  )
}
