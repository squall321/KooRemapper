// 세션의 「억지끼움」 — 부품 정보 · 설치 정보를 검사하고, 자리에 맞춰 누를 pressmap 설정을 만든다
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Layers } from 'lucide-react'
import { pressfitCheck, pressmapConfig, type PressfitPartRow } from '@/shared/api/endpoints'
import type { PressfitAssumption, PressfitCheckResult, PressfitNote, PressfitRange, PressmapConfigResult, SessionDetail, SessionFile } from '@/shared/api/types'
import { Badge, Button, Card, CardBody, CardHeader, FormField, Input, Select, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'
import { firstDeck, isDeck, isPressfitFile } from './decks'

type Basis = '' | 'free' | 'installed'
type Row = { pids: string; file: string; basis: Basis; method: 'stress' | 'refgeom'; flipped: '' | 'no' | 'yes' }
const EMPTY: Row = { pids: '', file: '', basis: '', method: 'stress', flipped: '' }
const ROLE: Record<string, string> = { hard: '단단함', soft: '무름(눌림)', thin: '얇음', unknown: '모름' }

const numbers = (s: string) => s.split(/[\s,·]+/).filter(Boolean).map(Number)
const num = (v: number | null | undefined) => (v == null ? '—' : Number(v.toPrecision(4)).toString())
const height = (h: PressfitRange | null) => (h ? `${num(h.p50)} mm${h.max - h.min > 1e-6 ? ` (${num(h.min)} ~ ${num(h.max)})` : ''}` : '표에 줄이 없음')
const extra = (basis: Basis) => (basis ? { extra: { thickness_basis: basis } } : {})

function Notes({ title, rows, tone }: { title: string; rows?: PressfitNote[]; tone?: string }) {
  if (!rows?.length) return null
  return (
    <div className={tone}>
      <div className="font-medium">{title} {rows.length}가지</div>
      <ul className="list-disc pl-4">{rows.map((r, i) => <li key={i} className="break-words"><span className="font-mono text-xs">{r.field}</span> — {r.text}{r.who && <span className="text-muted"> ({r.who})</span>}</li>)}</ul>
    </div>
  )
}

function Assumptions({ rows }: { rows?: PressfitAssumption[] }) {
  if (!rows?.length) return null
  return (
    <div>
      <div className="font-medium">가정 {rows.length}가지</div>
      <ul className="list-disc pl-4">{rows.map((a, i) => <li key={i} className="break-words"><span className="font-mono text-xs">{a.field}</span> — {a.used}. <span className="text-muted">{[a.why, a.effect].filter(Boolean).join(' · ')}</span></li>)}</ul>
    </div>
  )
}

function Checked({ r }: { r: PressfitCheckResult }) {
  const part = r.kind === 'flatpart'
  return (
    <div className="space-y-2 text-[13px]" role="group" aria-label="검사 결과">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={r.ok ? 'succeeded' : 'failed'}>{r.ok ? '쓸 수 있음' : '고칠 것 있음'}</Badge>
        <span>{part ? `부품 정보 · ${r.app ?? '손으로 적음'}${r.view?.name ? ` · ${r.view.name}` : ''}` : `설치 정보 · 자리 ${r.seats?.length ?? 0}곳`}</span>
        {part && r.ok && <Badge tone={r.press_ready ? 'succeeded' : 'canceled'}>{r.press_ready ? '누를 수 있음' : '이대로는 누르지 않음'}</Badge>}
      </div>
      {part && !!r.view?.layers?.length && (
        <div>층(아래 → 위) — {r.view.layers.map((l) => {
          const law = r.laws?.find((x) => x.layer === l.index)
          return `${l.index}. ${l.name ?? '이름 없음'} ${num(l.thickness_mm)} mm${law ? (law.kind === 'modulus' ? ` · ${num(law.modulus_MPa)} MPa` : law.kind === 'curve' ? ` · 곡선 ${law.points}점` : ' · 눌리지 않음') : ''}`
        }).join(' / ')}</div>
      )}
      {r.view?.already_installed && <div className="text-muted">이미 조립 두께에서 시작하는 재료입니다. {r.view.already_installed.why}</div>}
      {r.view?.own_prestress && <div className="text-muted">제 초기응력을 가진 부품입니다({r.view.own_prestress.file}). {r.view.own_prestress.why}</div>}
      {r.seats?.map((s) => <div key={s.region}>자리 {s.region} — {s.hard_below} ↑ {s.order.join(' · ') || '사이에 층 없음'} ↑ {s.hard_above} · 높이 {height(s.height_mm)}</div>)}
      <Notes title="고칠 것" rows={r.problems} tone="text-danger" />
      <Notes title="누르려면 더 필요한 것" rows={r.needs_for_press} />
      <Notes title="정해지지 않은 자리" rows={r.unresolved?.map((u) => ({ field: u.parts.join(' · ') || u.type, text: u.question ?? u.type }))} />
      {!!r.uncovered?.length && <div className="text-warning">한 자리도 재지 않은 부품 — {r.uncovered.join(', ')}</div>}
      <Assumptions rows={r.assumptions} />
      <Notes title="알릴 것" rows={r.warnings} tone="text-muted" />
    </div>
  )
}

function Made({ r }: { r: PressmapConfigResult }) {
  return (
    <div className="space-y-2 text-[13px]" role="group" aria-label="만든 설정">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={r.ready ? 'succeeded' : 'canceled'}>{r.ready ? '설정을 만들었습니다' : '정할 것이 남아 만들지 않았습니다'}</Badge>
        {r.files.map((f) => <span key={f.id} className="font-mono text-xs">{f.filename}</span>)}
      </div>
      <Notes title="정할 것" rows={r.needs} tone="text-danger" />
      {r.preview.map((p) => (
        <div key={p.seat}>{p.seat} — 자리 {height(p.height_mm)}{p.free_mm !== undefined && ` · 누르기 전 ${num(p.free_mm)} mm`}{p.pressure_MPa && ` · 압력 ${num(p.pressure_MPa.p50)} MPa(가장 눌린 곳 ${num(p.pressure_MPa.max)})`}
          {p.compression && ` · 압축률 ${Object.entries(p.compression).map(([k, v]) => `${k} ${v.map((e) => `${(e * 100).toFixed(1)} %`).join(' / ')}`).join(' · ')}`}
          {p.note && <span className="text-warning"> {p.note}</span>}</div>
      ))}
      {r.ready && r.preview.length > 0 && <div className="text-xs text-muted">압력과 압축률은 손계산입니다. 실제 값은 pressmap 의 보고를 봅니다.</div>}
      <Assumptions rows={r.assumptions} />
      {!!r.from_deck?.length && <div>상세를 켠 덱의 기록에서 찾은 번호 — {r.from_deck.map((b) => `${b.path} ${b.pids.join(' · ')}`).join(', ')}</div>}
      <Notes title="누르지 않는 자리" rows={r.left_out.map((l) => ({ field: l.parts ?? `자리 ${l.region}`, text: l.why }))} />
      <Notes title="알릴 것" rows={r.warnings} tone="text-muted" />
      {r.yaml && <pre className="overflow-x-auto rounded-lg bg-soft p-3 text-xs">{r.yaml}</pre>}
    </div>
  )
}

const BASIS = <><option value="">적힌 대로</option><option value="free">누르기 전 두께</option><option value="installed">조립한 뒤 두께</option></>

function CheckCard({ id, files }: { id: string; files: SessionFile[] }) {
  const [file, setFile] = useState('')
  const [basis, setBasis] = useState<Basis>('')
  const check = useMutation({ mutationFn: () => pressfitCheck(id, { files: [Number(file)], ...extra(basis) }) })
  return (
    <Card>
      <CardHeader className="flex items-center gap-2 text-sm font-medium"><Layers size={14} className="text-primary" aria-hidden /> 부품 정보 · 설치 정보 검사</CardHeader>
      <CardBody className="space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto] sm:items-end">
          <FormField label="검사할 파일">
            <Select value={file} onChange={(e) => { setFile(e.target.value); check.reset() }}>
              <option value="">부품 앱의 묶음 · JSON, 설치 정보 zip</option>
              {files.map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
            </Select>
          </FormField>
          <FormField label="두께 기준"><Select value={basis} onChange={(e) => { setBasis(e.target.value as Basis); check.reset() }}>{BASIS}</Select></FormField>
          <Button disabled={!file || check.isPending} onClick={() => check.mutate()}>검사</Button>
        </div>
        {check.isPending && <Spinner />}
        {check.isError && <QueryError error={check.error} onRetry={() => check.mutate()} what="검사하지 못했습니다" />}
        {check.data && <Checked r={check.data} />}
      </CardBody>
    </Card>
  )
}

function ConfigCard({ session, files }: { session: SessionDetail; files: SessionFile[] }) {
  const qc = useQueryClient()
  const decks = (session.files ?? []).filter((f) => isDeck(f, session.main_deck?.file_id))
  const [zip, setZip] = useState('')
  const [deck, setDeck] = useState('')
  const [drawn, setDrawn] = useState<Basis>('')
  const [rows, setRows] = useState<Record<string, Row>>({})
  const model = deck || String(firstDeck(session).file?.id ?? '')
  const install = useQuery({ queryKey: ['pressfit-install', session.id, zip], queryFn: () => pressfitCheck(session.id, { files: [Number(zip)] }), enabled: !!zip, retry: false })
  const got = install.data?.kind === 'setinstall' ? install.data : undefined
  // 자리에 나오는 부품만 — 그 밖의 부품은 누르기에 쓰이지 않는다
  const used = new Set(got?.seats?.flatMap((s) => [s.hard_below, ...s.order, s.hard_above]))
  const parts = got?.parts?.filter((p) => used.has(p.path)) ?? []
  const row = (path: string): Row => rows[path] ?? EMPTY
  const put = (path: string, some: Partial<Row>) => { make.reset(); setRows((r) => ({ ...r, [path]: { ...(r[path] ?? EMPTY), ...some } })) }
  const make = useMutation({
    mutationFn: () => pressmapConfig(session.id, {
      setinstall: Number(zip), model: Number(model), ...(drawn ? { drawn } : {}),
      parts: parts.map((p): PressfitPartRow => {
        const r = row(p.path)
        return { path: p.path, pids: numbers(r.pids), method: r.method, ...(r.file ? { files: [Number(r.file)], ...extra(r.basis) } : {}), ...(r.flipped ? { flipped: r.flipped === 'yes' } : {}) }
      }),
    }),
    onSuccess: (r) => { if (r.files.length) qc.invalidateQueries({ queryKey: ['session', session.id] }) },
  })
  const badPids = parts.some((p) => numbers(row(p.path).pids).some((n) => !Number.isInteger(n) || n <= 0))
  return (
    <Card>
      <CardHeader className="flex items-center gap-2 text-sm font-medium"><Layers size={14} className="text-primary" aria-hidden /> 누르기 설정 만들기</CardHeader>
      <CardBody className="space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <FormField label="설치 정보(StepForge)">
            <Select value={zip} onChange={(e) => { setZip(e.target.value); setRows({}); make.reset() }}>
              <option value="">설치 정보 zip</option>
              {files.filter((f) => /\.zip$/i.test(f.filename)).map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
            </Select>
          </FormField>
          <FormField label="누를 덱">
            <Select value={model} onChange={(e) => { setDeck(e.target.value); make.reset() }}>
              {!model && <option value="">덱을 고르십시오</option>}
              {decks.map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
            </Select>
          </FormField>
          <FormField label="덱에 그려진 두께"><Select value={drawn} onChange={(e) => { setDrawn(e.target.value as Basis); make.reset() }}>{BASIS}</Select></FormField>
        </div>
        {install.isLoading && <Spinner />}
        {install.isError && <QueryError error={install.error} onRetry={() => install.refetch()} what="설치 정보를 읽지 못했습니다" />}
        {install.data && !(got?.ok && parts.length) && (got ? <Checked r={got} /> : <div className="text-[13px] text-danger">StepForge 의 설치 정보가 아니라 부품 정보입니다. 설치 정보 zip 을 고르십시오.</div>)}
        {got?.ok && parts.length > 0 && (
          <>
            <table className="w-full text-[13px]" aria-label="부품과 덱 파트">
              <thead><tr className="border-b border-border text-left text-xs text-muted">
                <th className="py-1.5 font-medium">부품</th><th className="font-medium">덱 파트 번호</th><th className="font-medium">부품 정보</th><th className="font-medium">두께 기준</th><th className="font-medium">초기응력 · 방향</th>
              </tr></thead>
              <tbody className="divide-y divide-border">
                {parts.map((p) => {
                  const r = row(p.path)
                  const layered = numbers(r.pids).length > 1 && p.role !== 'hard'
                  return (
                    <tr key={p.path}>
                      <td className="py-1.5 pr-2"><div className="break-words">{p.path}</div><div className="text-xs text-muted">{ROLE[p.role]}</div></td>
                      <td className="pr-2"><Input aria-label={`${p.path} 덱 파트 번호`} value={r.pids} placeholder={p.body_uid ? '비우면 덱의 기록에서 찾음' : p.deck_pids?.length ? p.deck_pids.join(', ') : '예 20 또는 21, 22'} onChange={(e) => put(p.path, { pids: e.target.value })} /></td>
                      <td className="pr-2">{p.role === 'hard' ? <span className="text-muted">필요 없음</span> : (
                        <Select aria-label={`${p.path} 부품 정보`} value={r.file} onChange={(e) => put(p.path, { file: e.target.value })}>
                          <option value="">{p.role === 'soft' ? '파일을 고르십시오' : '없어도 됨'}</option>
                          {files.filter((f) => String(f.id) !== zip).map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
                        </Select>)}</td>
                      <td className="pr-2">{r.file && <Select aria-label={`${p.path} 두께 기준`} value={r.basis} onChange={(e) => put(p.path, { basis: e.target.value as Basis })}>{BASIS}</Select>}</td>
                      <td className="space-y-1">
                        {p.role === 'soft' && <Select aria-label={`${p.path} 초기응력`} value={r.method} onChange={(e) => put(p.path, { method: e.target.value as Row['method'] })}><option value="stress">초기응력 카드</option><option value="refgeom">기준 형상</option></Select>}
                        {layered && <Select aria-label={`${p.path} 방향`} value={r.flipped} onChange={(e) => put(p.path, { flipped: e.target.value as Row['flipped'] })}><option value="">방향을 적지 않음</option><option value="no">1번 층이 아래</option><option value="yes">1번 층이 위</option></Select>}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            {badPids && <div className="text-xs text-danger">덱 파트 번호는 0 보다 큰 정수를 쉼표로 띄어 적습니다.</div>}
            <Button variant="primary" disabled={!model || badPids || make.isPending} onClick={() => make.mutate()}>설정 만들기</Button>
          </>
        )}
        {make.isPending && <Spinner />}
        {make.isError && <QueryError error={make.error} onRetry={() => make.mutate()} what="설정을 만들지 못했습니다" />}
        {make.data && <Made r={make.data} />}
      </CardBody>
    </Card>
  )
}

export function PressfitPanel({ session, files, readOnly }: { session: SessionDetail; files: SessionFile[]; readOnly?: boolean }) {
  const mine = files.filter(isPressfitFile)
  return (
    <div className="space-y-4">
      <CheckCard id={session.id} files={mine} />
      {!readOnly && <ConfigCard session={session} files={mine} />}
    </div>
  )
}
