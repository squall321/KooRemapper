// 세션의 「개요」 — 덱 하나를 골라 무엇인지 · 먼저 볼 것 · 시간 간격 · 질량 · 돌릴 준비를 한눈에. 셈은 서버가 한다(GET …/overview)
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, Box, CheckCircle2, CircleHelp, CircleX, Download, GitCompare, Info, Play, UploadCloud } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { deckCompare, deckOverview, downloadFile, listSessionJobs } from '@/shared/api/endpoints'
import { errorMessage } from '@/shared/api/client'
import type { DeckFinding, DeckOverview, DeckStep, SessionDetail, SessionFile } from '@/shared/api/types'
import { Badge, Button, Card, CardBody, CardHeader, Select, Spinner, buttonClass } from '@/shared/ui/ui'
import { FactList } from '@/shared/components/FactList'
import { OpName } from '@/shared/components/OpName'
import { BarList } from '@/shared/components/BarList'
import { DeckThumb } from '@/shared/components/DeckThumb'
import { JobStatusBadge } from '@/shared/components/Labels'
import { QueryError } from '@/shared/components/QueryError'
import { cn, fmtDate } from '@/shared/lib/cn'
import { fmtAgo, fmtCount, fmtMass, fmtSeconds, fmtSize, sig } from '@/shared/lib/quantity'
import { OP_KO } from '@/shared/lib/operations'
import { firstDeck, topDecks } from './decks'
import { DropArea, UploadButtons } from './UploadButtons'
import type { Upload } from './useUpload'

type Go = (tab: string, op?: string) => void
const LEVEL: Record<DeckFinding['level'], [LucideIcon, string, string]> = {
  error: [CircleX, 'text-danger', '오류'], warn: [AlertTriangle, 'text-warning', '경고'], info: [Info, 'text-muted', '참고'],
}
const READY: Record<string, string> = { end: '끝나는 때', motion: '움직임', contact: '접촉', output: '결과 출력', files: '파일' }
const STATE: Record<string, [LucideIcon, string, string]> = {
  ok: [CheckCircle2, 'text-success', '있음'], missing: [AlertTriangle, 'text-warning', '없음'], unknown: [CircleHelp, 'text-muted', '알 수 없음'],
}
const TYPE_KO: Record<string, string> = { solid: '솔리드', shell: '셸', tshell: '두께 셸', other: '그 밖' }

export function OverviewTab({ session, upload, go }: { session: SessionDetail; upload?: Upload; go: Go }) {
  const files = session.files ?? []
  const decks = topDecks(files, session.main_deck?.file_id)
  const first = firstDeck(session)
  const [picked, setPicked] = useState<number | null>(null)
  const deck = decks.find((f) => f.id === picked) ?? first.file
  if (!deck) return <NoDeck session={session} upload={upload} go={go} />
  return <DeckView key={deck.id} session={session} deck={deck} decks={decks} guessed={first.guessed && picked === null} onPick={setPicked} go={go} mine={!!upload} />
}

function NoDeck({ session, upload, go }: { session: SessionDetail; upload?: Upload; go: Go }) {
  const n = session.files?.length ?? 0
  const body = (
    <Card>
      <CardBody className="flex flex-col items-center gap-3 px-6 py-14 text-center">
        <UploadCloud size={36} className="text-primary" aria-hidden />
        <div>
          <div className="text-base font-semibold">{n ? '아직 덱이 없습니다' : upload ? 'K파일을 올리면 시작됩니다' : '파일이 없는 세션입니다'}</div>
          <p className="mx-auto mt-1 max-w-md text-sm text-muted">
            {upload ? '이 자리에 끌어 놓거나 단추로 고르십시오. 올리면 질량 · 단위계 · 시간 간격 · 빠진 설정을 바로 보여 드립니다.' : '주인이 덱을 올리면 이 자리에 요지가 나옵니다.'}
          </p>
        </div>
        {upload && <UploadButtons upload={upload} size="md" />}
        {upload && (
          <p className="text-xs text-muted">
            덱 대신 낙하 · 충격 리포트를 판독하려면 <button type="button" className="text-primary hover:underline" onClick={() => go('reports')}>리포트 올리기</button>
          </p>
        )}
      </CardBody>
    </Card>
  )
  return upload ? <DropArea upload={upload} className="rounded-xl">{body}</DropArea> : body
}

function DeckView({ session, deck, decks, guessed, onPick, go, mine }: {
  session: SessionDetail; deck: SessionFile; decks: SessionFile[]; guessed: boolean; onPick: (id: number) => void; go: Go; mine: boolean
}) {
  const q = useQuery({ queryKey: ['session', session.id, 'overview', deck.id], queryFn: () => deckOverview(session.id, deck.id), staleTime: 60_000 })
  const [err, setErr] = useState<string | null>(null)
  const o = q.data
  return (
    <div className="space-y-4">
      <Card>
        <div className="grid gap-5 p-4 sm:p-5 md:grid-cols-[minmax(0,300px)_minmax(0,1fr)]">
          <Link to={`/sessions/${session.id}/files/${deck.id}/view`} className="group relative block" aria-label={`${deck.filename} 3D 보기`}>
            <DeckThumb sessionId={session.id} fileId={deck.id} className="aspect-[3/2] w-full" />
            <span className="absolute bottom-2 right-2 inline-flex items-center gap-1 rounded-lg border border-border bg-surface/90 px-2 py-1 text-xs font-medium group-hover:border-edge group-hover:text-primary"><Box size={13} aria-hidden /> 3D 보기</span>
          </Link>
          <div className="flex min-w-0 flex-col gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {decks.length > 1
                ? <Select value={deck.id} onChange={(e) => onPick(Number(e.target.value))} aria-label="보는 덱" className="w-auto max-w-full font-medium">{decks.map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}</Select>
                : <span className="truncate font-medium" title={deck.filename}>{deck.filename}</span>}
              {o?.unit?.system && <Badge title="재질의 밀도 크기로 짐작한 단위계입니다">{o.unit.system}</Badge>}
              <span className="flex-1" />
              <Button size="sm" variant="outline" onClick={() => downloadFile(session.id, deck.id, setErr).catch((e) => setErr(errorMessage(e)))}><Download size={13} aria-hidden /> 내려받기</Button>
            </div>
            {guessed && <p className="text-xs text-muted">주 덱을 하나로 정하지 못해 요소가 가장 많은 덱을 보입니다. 위에서 바꿀 수 있습니다.</p>}
            {err && <p role="alert" className="text-xs text-danger">{err}</p>}
            {q.isLoading ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="덱의 요지를 불러오지 못했습니다" /> : o && (
              <>
                <p className="text-[17px] font-semibold leading-snug [text-wrap:pretty]">{o.purpose ?? (o.measured ? '무엇을 푸는 덱인지 적은 카드가 없습니다.' : o.headline)}</p>
                {!o.measured && o.why && <p className="text-sm text-muted">{o.why}</p>}
                {o.facts && <Facts o={o} />}
              </>
            )}
          </div>
        </div>
      </Card>

      {o && (
        <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)]">
          <div className="min-w-0 space-y-4">
            <Findings rows={o.findings} mine={mine} measured={o.measured} go={go} view={`/sessions/${session.id}/files/${deck.id}/view`} />
            {o.time_step && <TimeStep t={o.time_step} />}
            {o.mass_parts.length > 0 && <Mass o={o} />}
          </div>
          <div className="min-w-0 space-y-4">
            {session.derived_from && <AgainstSource session={session} fileId={deck.id} go={go} />}
            {o.ready.length > 0 && <Ready rows={o.ready} mine={mine} go={go} />}
            <RecentWork session={session} go={go} mine={mine} />
            {o.measured && <Trust o={o} />}
          </div>
        </div>
      )}
    </div>
  )
}

/** 제품에서 뺀 무거운 파트의 이름과 질량 — 「15번 FLOOR 14.0 kg」. */
function bulkText(rows: NonNullable<DeckOverview['facts']>['bulk']): string {
  const first = rows[0]
  return `${first.pid}번 ${first.title}`.trim() + (rows.length > 1 ? ` 외 ${rows.length - 1}개` : first.grams != null ? ` ${fmtMass(first.grams)}` : '')
}

function Facts({ o }: { o: DeckOverview }) {
  const f = o.facts!
  const types = Object.entries(f.elements_by_type).filter(([, n]) => n).sort((x, y) => y[1] - x[1])
  const rows: [string, string, string?][] = [
    ['파트', fmtCount(f.parts), `재질 ${fmtCount(f.materials)}가지`],
    ['요소', fmtCount(f.elements), types.map(([k, n]) => `${TYPE_KO[k] ?? k} ${fmtCount(n)}`).join(' · ')],
    ['질량', f.core_mass_g != null ? fmtMass(f.core_mass_g) : f.core_mass != null ? sig(f.core_mass) : '—',
      f.mass_unknown ? `못 센 파트 ${f.mass_unknown}개` : f.bulk.length ? `${bulkText(f.bulk)} 빼고` : f.mass_g == null && f.mass != null ? '덱 단위' : undefined],
    ['크기', f.size_mm ? fmtSize(f.size_mm, '') : fmtSize(f.size, ''), f.size_mm ? (f.bulk.length ? 'mm · 바닥판 따위 빼고' : 'mm') : f.size ? '덱 단위' : undefined],
    ['접촉', fmtCount(f.contacts), f.ties ? `묶는 접촉 ${f.ties}개` : undefined],
  ]
  return <FactList className="mt-auto border-t border-border pt-3" rows={rows.map(([name, value, sub]) => ({ name, value, sub, wide: name === '크기' }))} />
}

function Findings({ rows, mine, measured, go, view }: { rows: DeckFinding[]; mine: boolean; measured: boolean; go: Go; view: string }) {
  const [all, setAll] = useState(false)
  const shown = all ? rows : rows.slice(0, 5)
  const counts = (['error', 'warn', 'info'] as const).map((l) => [LEVEL[l][2], rows.filter((r) => r.level === l).length] as const).filter(([, n]) => n > 0)
  return (
    <Card>
      <CardHeader className="flex items-center gap-2">
        <h2 className="text-sm font-semibold">먼저 볼 것</h2>
        <span className="text-xs text-muted">{counts.map(([name, n]) => `${name} ${n}`).join(' · ')}</span>
      </CardHeader>
      {!rows.length ? (
        <CardBody className="flex items-start gap-2.5 text-sm">
          <CheckCircle2 size={17} className="mt-0.5 shrink-0 text-success" aria-hidden />
          <div><div className="font-medium">눈에 띄는 것이 없습니다</div>
            <div className="text-muted">{measured ? '빠진 파일, 단위와 물성의 크기, 시간 간격, 접촉, 이어지지 않은 파트를 보았습니다.' : '파트 표가 없어 빠진 파일만 보았습니다.'}</div></div>
        </CardBody>
      ) : (
        <ul className="divide-y divide-border">
          {shown.map((r, i) => {
            const [Icon, tone, name] = LEVEL[r.level]
            return (
              <li key={`${r.code}-${i}`} className="flex items-start gap-2.5 px-4 py-3">
                <Icon size={17} className={cn('mt-0.5 shrink-0', tone)} aria-label={name} />
                <div className="min-w-0 flex-1">
                  <div className={cn('text-sm [text-wrap:pretty]', r.level === 'info' ? 'text-fg' : 'font-medium')}>{r.title}</div>
                  {r.detail && <div className="mt-0.5 text-[13px] text-muted">{r.detail}</div>}
                  {(r.pids.length > 0 || (mine && r.op)) && (
                    <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-xs">
                      {mine && r.op && <button type="button" className="inline-flex items-center gap-1 font-medium text-primary hover:underline" title={OP_KO[r.op]} onClick={() => go('run', r.op!)}><Play size={11} aria-hidden /> {r.op} 열기</button>}
                      {r.pids.length > 0 && <Link to={`${view}?part=${r.pids[0]}`} className="inline-flex items-center gap-1 font-medium text-primary hover:underline"><Box size={12} aria-hidden /> 3D에서 보기</Link>}
                    </div>
                  )}
                </div>
              </li>
            )
          })}
          {rows.length > 5 && (
            <li className="px-4 py-2"><button type="button" className="text-xs font-medium text-primary hover:underline" onClick={() => setAll((v) => !v)} aria-expanded={all}>{all ? '접기' : `${rows.length - 5}건 더 보기`}</button></li>
          )}
        </ul>
      )}
    </Card>
  )
}

function TimeStep({ t }: { t: NonNullable<DeckOverview['time_step']> }) {
  const g = t.governing
  const known = t.seconds != null
  const cost = (p: DeckStep) => (known ? 1e-3 / p.seconds! : 1 / p.dt)
  const light = !t.scaled && t.light && t.light.gain >= 1.5 ? t.light : null
  // 묶음이 크면 앞의 다섯과 묶음 다음의 셋만 — 똑같은 막대 여덟 줄은 아무 말도 하지 않는다
  const skip = light && light.count > 5 && t.after.length > 0 ? light.count - 5 : 0
  const row = (p: DeckStep, strong: boolean) => ({
    key: p.pid, name: p.title || `파트 ${p.pid}`, hint: String(p.pid), strong, value: cost(p),
    text: known ? fmtCount(Number(cost(p).toPrecision(3))) : `${((cost(p) / cost(t.parts[0])) * 100).toPrecision(3)}%`,
    title: `${p.pid}번 ${p.title}\n시간 간격 ${known ? fmtSeconds(p.seconds) : sig(p.dt)}\n가장 작은 요소 ${p.element ?? '모름'} · 길이 ${sig(p.length)}\n${p.material ?? ''}`,
  })
  const held = new Set(light?.pids)
  return (
    <Card>
      <CardHeader><h2 className="text-sm font-semibold">시간 간격</h2></CardHeader>
      <CardBody className="space-y-4">
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
          <div><span className="text-2xl font-bold tabular-nums">{known ? fmtSeconds(t.seconds) : sig(t.dt)}</span> <span className="text-xs text-muted">{known ? '어림' : '덱 단위 · 어림'}</span></div>
          {t.cycles != null && <div className="text-sm text-muted">끝까지 <b className="font-semibold text-fg tabular-nums">{fmtCount(Number(t.cycles.toPrecision(3)))}</b>단계</div>}
          {light ? <div className="text-sm text-muted">가벼운 파트 {light.count}개만 풀면 <b className="font-semibold text-fg tabular-nums">{light.gain.toFixed(light.gain < 10 ? 1 : 0)}배</b> 빨라집니다</div>
            : t.gain != null && t.gain >= 1.05 && !t.scaled && <div className="text-sm text-muted">정하는 파트만 풀면 <b className="font-semibold text-fg tabular-nums">{t.gain.toFixed(1)}배</b> 빨라집니다</div>}
        </div>
        <p className="text-[13px] text-muted">
          <b className="font-medium text-fg">{g.pid}번 {g.title}</b>{g.element ? `의 요소 ${g.element}번` : ''}(길이 {sig(g.length)})이 정합니다.
          {t.scaled && ` 질량 스케일링이 이 값으로 잡아 둡니다. 없으면 ${known ? fmtSeconds((t.seconds! / t.dt) * t.natural) : sig(t.natural)} 입니다.`}
        </p>
        {t.parts.length > 1 && (
          <div>
            <div className="mb-2 text-xs text-muted">{known ? '1 ms를 푸는 데 필요한 단계 수 — 막대가 길수록 해석을 느리게 하는 파트입니다' : '시간 간격의 역수 — 막대가 길수록 해석을 느리게 하는 파트입니다'}</div>
            <BarList label="파트마다 필요한 단계 수" rows={t.parts.slice(0, skip ? 5 : 8).map((p) => row(p, held.has(p.pid) || p.pid === g.pid))} />
            {skip > 0 && (
              <>
                <div className="my-2 text-xs text-muted">비슷하게 가벼운 파트 {skip}개를 줄였습니다. 묶음의 질량은 모두 합쳐 제품의 {(light!.share * 100).toPrecision(2)}%입니다. 그다음 파트는 아래와 같습니다.</div>
                <BarList label="가벼운 묶음 다음 파트의 단계 수" max={cost(t.parts[0])} rows={t.after.map((p) => row(p, false))} />
              </>
            )}
          </div>
        )}
        {(t.unknown.length > 0 || t.rigid.length > 0 || t.basis === 'edge') && (
          <p className="text-xs text-muted">
            {t.rigid.length > 0 && `강체 ${t.rigid.length}개는 시간 간격을 정하지 않아 뺐습니다. `}
            {t.unknown.length > 0 && `물성이나 식이 없어 세지 못한 파트가 ${t.unknown.length}개 있습니다. `}
            {t.basis === 'edge' && '요소 길이를 재기 전에 올린 파일이라 가장 짧은 변으로 어림했습니다. 다시 올리면 더 정확해집니다.'}
          </p>
        )}
      </CardBody>
    </Card>
  )
}

function Mass({ o }: { o: DeckOverview }) {
  const f = o.facts!
  const g = f.mass_g != null
  const rest = 1 - o.mass_parts.reduce((n, p) => n + p.share, 0)
  return (
    <Card>
      <CardHeader><h2 className="text-sm font-semibold">질량</h2></CardHeader>
      <CardBody className="space-y-4">
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2">
          <div><span className="text-2xl font-bold tabular-nums">{g ? fmtMass(f.core_mass_g) : sig(f.core_mass)}</span>{!g && <span className="text-xs text-muted"> 덱 단위</span>}</div>
          {f.bulk.length > 0 && <div className="text-sm text-muted">{bulkText(f.bulk)}은 뺐습니다</div>}
          {o.mass_parts[0].share >= 0.25 && <div className="text-sm text-muted"><b className="font-semibold text-fg">{o.mass_parts[0].title || `파트 ${o.mass_parts[0].pid}`}</b> 하나가 {Math.round(o.mass_parts[0].share * 100)}%입니다</div>}
        </div>
        <BarList label="질량이 큰 파트" rows={o.mass_parts.map((p) => ({
          key: p.pid, name: p.title || `파트 ${p.pid}`, hint: String(p.pid), value: p.share, strong: false, text: g ? fmtMass(p.grams) : sig(p.mass),
          title: `${p.pid}번 ${p.title}\n${g ? fmtMass(p.grams) : sig(p.mass)} · 제품의 ${(p.share * 100).toFixed(1)}%`,
        }))} />
        <p className="text-xs text-muted">
          {rest > 0.005 && `나머지 파트의 합은 ${(rest * 100).toFixed(rest < 0.1 ? 1 : 0)}%입니다. `}
          재질 — {o.materials.slice(0, 5).map((m) => `${(m.material ?? '모름').replace(/^\*?MAT_/, '')} ${m.parts}개`).join(' · ')}{f.materials > 5 && o.materials.length > 5 ? ' …' : ''}
        </p>
      </CardBody>
    </Card>
  )
}

function Ready({ rows, mine, go }: { rows: DeckOverview['ready']; mine: boolean; go: Go }) {
  const ok = rows.filter((r) => r.state === 'ok').length
  return (
    <Card>
      <CardHeader className="flex items-center gap-2"><h2 className="text-sm font-semibold">돌릴 준비</h2><span className="text-xs text-muted">{rows.length}가지 중 {ok}가지 있음</span></CardHeader>
      <ul className="divide-y divide-border">
        {rows.map((r) => {
          const [Icon, tone, name] = STATE[r.state]
          return (
            <li key={r.key} className="flex items-start gap-2.5 px-4 py-2.5 text-sm">
              <Icon size={16} className={cn('mt-0.5 shrink-0', tone)} aria-label={name} />
              <div className="min-w-0 flex-1"><div className="font-medium">{READY[r.key] ?? r.key}</div><div className="text-[13px] text-muted">{r.text}</div></div>
              {mine && r.op && <button type="button" onClick={() => go('run', r.op!)} className={buttonClass('outline', 'sm', 'shrink-0')} aria-label={`${READY[r.key] ?? r.key} 넣기 — ${r.op}`}>넣기</button>}
            </li>
          )
        })}
      </ul>
    </Card>
  )
}

/** 원본에서 갈라진 세션(부품 앱 · 이월 · 후보)이면 원본과의 차이 한 줄 — 자세한 표는 「비교」 에 있다. */
function AgainstSource({ session, fileId, go }: { session: SessionDetail; fileId: number; go: Go }) {
  const q = useQuery({
    queryKey: ['deck-compare', session.id, fileId, 'source', session.derived_from!.session_id, null, session.updated_at, session.files?.length ?? 0],
    queryFn: () => deckCompare({ a: undefined, b: { session_id: session.id, file_id: fileId } }), retry: false,
  })
  const tone = q.data?.verdict === 'broken' ? 'failed' : q.data?.verdict === 'check' ? 'canceled' : 'succeeded'
  return (
    <Card>
      <CardHeader className="flex items-center gap-2"><GitCompare size={14} className="text-primary" aria-hidden /><h2 className="text-sm font-semibold">원본과 견주면</h2></CardHeader>
      <CardBody className="space-y-2 text-sm">
        {q.isLoading ? <Spinner /> : q.data
          ? <><Badge tone={tone}>{q.data.verdict === 'broken' ? '덱이 온전하지 않음' : q.data.verdict === 'check' ? '확인할 것 있음' : '걸린 것 없음'}</Badge><p>{q.data.summary}</p></>
          : <p className="text-muted">견줄 덱을 저절로 정하지 못했습니다. 비교에서 고르십시오.</p>}
        <button type="button" onClick={() => go('compare')} className="text-xs font-medium text-primary hover:underline">비교 자세히 →</button>
      </CardBody>
    </Card>
  )
}

function RecentWork({ session, go, mine }: { session: SessionDetail; go: Go; mine: boolean }) {
  const q = useQuery({
    queryKey: ['jobs', session.id, 'recent'], queryFn: () => listSessionJobs(session.id, { limit: 4, offset: 0 }),
    refetchInterval: (x) => (x.state.data?.items.some((j) => j.status === 'queued' || j.status === 'running') ? 3000 : false),
  })
  return (
    <Card>
      <CardHeader className="flex items-center gap-2"><h2 className="text-sm font-semibold">최근 작업</h2>{!!q.data?.total && <span className="text-xs text-muted">{q.data.total}건</span>}
        <button type="button" onClick={() => go('run')} className="ml-auto text-xs font-medium text-primary hover:underline">{mine ? '실행으로 →' : '모두 보기 →'}</button></CardHeader>
      {q.isLoading ? <CardBody><Spinner /></CardBody> : q.isError ? <CardBody><QueryError error={q.error} onRetry={() => q.refetch()} what="작업 이력을 불러오지 못했습니다" /></CardBody>
        : !q.data?.items.length ? <CardBody className="text-sm text-muted">이 세션에서 낸 작업이 없습니다.</CardBody> : (
          <ul className="divide-y divide-border">
            {q.data.items.map((j) => (
              <li key={j.id} className="flex items-center gap-2 px-4 py-2 text-sm">
                <JobStatusBadge status={j.status} />
                <Link to={`/jobs/${j.id}`} className="min-w-0 flex-1 truncate hover:text-primary hover:underline" title={OP_KO[j.operation]}><OpName op={j.operation} /></Link>
                <span className="shrink-0 text-xs text-muted" title={fmtDate(j.created_at)}>{fmtAgo(j.created_at)}</span>
              </li>
            ))}
          </ul>
        )}
    </Card>
  )
}

function Trust({ o }: { o: DeckOverview }) {
  return (
    <details className="rounded-xl border border-border bg-surface text-[13px]">
      <summary className="cursor-pointer rounded-xl px-4 py-3 text-sm font-semibold">어디까지 믿을 수 있나</summary>
      <ul className="list-disc space-y-1.5 px-4 pb-4 pl-8 text-muted">
        <li>{o.unit?.system ? `단위계는 재질의 밀도 크기로 짐작했습니다(${o.unit.system}). 덱에는 단위가 적혀 있지 않습니다.` : '밀도로 단위계를 짐작하지 못해 값을 덱 단위 그대로 보입니다.'}</li>
        <li>시간 간격은 요소의 길이와 재질의 음속으로 어림한 처음 값입니다. 접촉의 강성과 변형 뒤에 줄어드는 것은 셈에 없습니다.</li>
        <li>질량은 요소의 부피와 밀도, 셸의 넓이당 비구조 질량(MAREA)으로 셌습니다. 집중 질량(*ELEMENT_MASS)과 *PART_INERTIA에 적은 질량은 들어 있지 않습니다.</li>
        <li>파일을 올릴 때 잰 값입니다. 해석이 맞는지, 결과가 맞는지는 판정하지 않습니다.</li>
      </ul>
    </details>
  )
}
