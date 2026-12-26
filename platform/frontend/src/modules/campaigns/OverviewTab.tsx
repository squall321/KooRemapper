// 캠페인 개요 탭 — 결론(기준을 넘었나 · 가장 나쁜 파트와 방향)과 방향 지도, 기준마다의 여유 · 파트 · 할 일 · 런이 얼마나 왔나, 아래에 설명 칸(고치기 · 지우기)과 판정 설정. 문장은 서버가 짓는다(GET /campaigns/{id}/overview)
import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, CircleHelp, Compass, Gauge, Layers, ListX, Pencil, Target, Trash2, TriangleAlert } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Button, Card, CardBody, CardHeader, Spinner } from '@/shared/ui/ui'
import { BarList } from '@/shared/components/BarList'
import { Modal } from '@/shared/components/Modal'
import { ConfirmDialog } from '@/shared/components/ConfirmDialog'
import { QueryError } from '@/shared/components/QueryError'
import { cn, fmtDate } from '@/shared/lib/cn'
import type { ReportFact } from '@/shared/api/types'
import { DirectionMap, fmtVal } from '@/modules/sessions/ReportVisuals'
import { campaignOverview, conflictCampaignId, deleteCampaign, THRESHOLD_INFO, THRESHOLD_KEYS, updateCampaign, type Campaign, type CampaignOverview, type OverviewCheck } from './api'
import { CampaignFieldsForm } from './CampaignFieldsForm'
import { useCampaignRefresh } from './parts'

type GoTab = (tab: string, view?: string | null) => void
const POINT: Record<CampaignOverview['points'][number]['key'], LucideIcon> = { over: Gauge, rest: Gauge, top: Target, where: Compass, crowd: Layers, left_out: ListX }
const TAB_NAME: Record<string, string> = { intake: '반입', health: '건강', analysis: '분석', compare: '비교', settings: '설정', bundles: '묶음' }

export function OverviewTab({ campaign: c, onTab }: { campaign: Campaign; onTab: GoTab }) {
  const q = useQuery({ queryKey: ['campaign-analysis', c.campaign_id, 'overview'], queryFn: () => campaignOverview(c.campaign_id), staleTime: 30_000 })
  return (
    <div className="space-y-4">
      {q.isLoading ? <Card><CardBody><Spinner /></CardBody></Card>
        : q.isError || !q.data ? <Card><CardBody><QueryError error={q.error} onRetry={() => q.refetch()} what="캠페인의 결론을 불러오지 못했습니다" /></CardBody></Card>
        : <Conclusion o={q.data} onTab={onTab} />}
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <About campaign={c} />
        <Rules campaign={c} onTab={onTab} />
      </div>
    </div>
  )
}

function Conclusion({ o, onTab }: { o: CampaignOverview; onTab: GoTab }) {
  const navigate = useNavigate()
  const facts = useMemo<ReportFact[]>(() => (o.map?.points ?? []).map((p) => ({
    case_key: p.key, identity: { angle: { name: p.name, lon: p.lon, lat: p.lat } }, part_id: Number(o.map!.part_id), part_name: o.map!.name, quantity: o.map!.metric, value: p.value,
  })), [o.map])
  const what = o.metric === 'peak_g' ? '가속도' : '응력'
  const showMap = !!o.map && facts.length >= 3
  const measured = o.checks.length + o.parts.length > 0      // 아직 잰 것이 없으면 왼쪽 단을 두지 않는다
  return (
    <>
      <Card>
        <section aria-label="캠페인 결론" className={cn('grid gap-6 p-4 sm:p-5', showMap && 'lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]')}>
          <div className="min-w-0 space-y-4">
            <p className="text-[19px] font-semibold leading-snug [text-wrap:pretty]">{o.headline}</p>
            {o.points.length > 0 && (
              <ul className="space-y-2.5 text-sm leading-relaxed">
                {o.points.map((p, i) => {
                  const Icon = POINT[p.key]
                  return <li key={i} className="flex gap-2.5"><Icon size={16} className="mt-1 shrink-0 text-primary" aria-hidden /><span className="min-w-0">{p.text}</span></li>
                })}
              </ul>
            )}
          </div>
          {showMap && <DirectionMap facts={facts} name={o.map!.name} what={o.map!.what} unit={o.map!.unit} limit={o.map!.limit} onOpen={() => onTab('analysis', 'sphere')} />}
        </section>
      </Card>

      <div className={cn('grid items-start gap-4', measured && 'lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]')}>
        {measured && <div className="min-w-0 space-y-4">
          {o.checks.length > 0 && (
            <Card>
              <CardHeader className="flex flex-wrap items-baseline gap-x-2"><h2 className="text-base font-semibold">기준에 얼마나 찼나</h2><span className="text-[13px] text-muted">많이 찬 차례 · 세로선이 기준</span></CardHeader>
              <CardBody><Checks rows={o.checks} /></CardBody>
            </Card>
          )}
          {o.parts.length > 0 && (
            <Card>
              <CardHeader className="flex flex-wrap items-baseline gap-x-2"><h2 className="text-base font-semibold">파트마다 가장 큰 {what}</h2><span className="text-[13px] text-muted">누르면 그 값이 나온 리포트를 엽니다</span></CardHeader>
              <CardBody>
                <BarList label={`파트마다 가장 큰 ${what}`} onPick={(k) => navigate(`/reports/${o.parts.find((p) => p.part_id === k)!.report_id}`)}
                         rows={o.parts.map((p, i) => ({ key: p.part_id, name: p.name, value: p.value, text: `${fmtVal(p.value)} ${o.unit}`, strong: i === 0, note: p.where, title: spotTitle(p) }))} />
              </CardBody>
            </Card>
          )}
        </div>}
        <div className={measured ? 'min-w-0 space-y-4' : cn('grid min-w-0 items-start gap-4', o.counted.listed > 0 && 'lg:grid-cols-2')}>
          <Card>
            <CardHeader><h2 className="text-base font-semibold">다음에 할 일</h2></CardHeader>
            <ul className="divide-y divide-border" aria-label="다음에 할 일">
              {o.next.map((n) => (
                <li key={n.text} className="flex items-center gap-3 px-4 py-2.5 text-[13px] leading-relaxed">
                  <span className="min-w-0 flex-1">{n.text}</span>
                  <Button size="sm" variant="outline" className="shrink-0" onClick={() => onTab(n.tab, n.view)}>{TAB_NAME[n.tab] ?? n.tab} <ArrowRight size={13} aria-hidden /></Button>
                </li>
              ))}
            </ul>
          </Card>
          {o.counted.listed > 0 && <Runs o={o} />}
          {o.sides.length > 1 && o.subject && (
            <Card>
              <CardHeader><h2 className="text-base font-semibold">어느 쪽으로 떨어질 때 나쁜가</h2></CardHeader>
              <CardBody className="space-y-2">
                <BarList label={`떨어진 쪽마다 가장 큰 ${o.subject.what}`} rows={o.sides.map((s, i) => ({ key: s.side, name: s.side, hint: `${s.deck ? `덱 ${s.deck} · ` : ''}${s.n}개`, value: s.value, text: `${fmtVal(s.value)} ${o.subject!.unit}`.trim(), strong: i === 0, title: `가장 나쁜 방향 ${s.where}` }))} />
                <p className="text-xs text-muted">{o.subject.name} 파트의 {o.subject.what} 값입니다. 모서리와 꼭짓점은 닿는 면마다 셉니다.</p>
              </CardBody>
            </Card>
          )}
          {o.caveats.length > 0 && (
            <Card>
              <CardHeader><h2 className="text-base font-semibold">어디까지 믿을 수 있나</h2></CardHeader>
              <CardBody>
                <ul className="space-y-2 text-[13px] leading-relaxed">
                  {o.caveats.map((x) => <li key={x} className="flex gap-2"><CircleHelp size={15} className="mt-0.5 shrink-0 text-muted" aria-hidden /><span className="min-w-0">{x}</span></li>)}
                </ul>
              </CardBody>
            </Card>
          )}
        </div>
      </div>
    </>
  )
}

const spotTitle = (p: { run_key?: string; label?: string | null }) => [`런 ${p.run_key}`, p.label && `덱 축 ${p.label}`].filter(Boolean).join(' · ')

/** 기준의 몇 % — 100% 로 뭉개지는 값은 넘었는지 보일 때까지 자리를 늘린다(서버의 문장과 같다) */
function share(ratio: number): string {
  for (const n of [0, 1, 2, 3]) if ((ratio * 100).toFixed(n) !== (100).toFixed(n)) return `${(ratio * 100).toFixed(n)}%`
  return '100%'
}

/** 기준마다의 여유 — 막대는 기준의 몇 % 인가, 세로선이 기준(100 %). 넘은 것은 색 말고 그림과 글로도 */
function Checks({ rows }: { rows: OverviewCheck[] }) {
  const top = Math.max(1.2, ...rows.map((r) => r.ratio ?? 0))
  return (
    <ul aria-label="기준마다의 여유" className="space-y-3">
      {rows.map((r, i) => {
        const over = r.ratio != null && r.ratio >= 1
        const unit = r.unit ? ` ${r.unit}` : ''
        return (
          <li key={i} title={r.run_key ? spotTitle(r) : undefined} className="grid gap-x-3 gap-y-1 text-[13px] sm:grid-cols-[minmax(0,14rem)_1fr] sm:items-center">
            <span className="min-w-0">
              <span className="block truncate font-medium">{r.report_id ? <Link to={`/reports/${r.report_id}`} className="hover:text-primary hover:underline">{r.target}</Link> : r.target}{r.scope && <span className="ml-1.5 text-xs font-normal text-muted">{r.scope}</span>}</span>
              <span className="block truncate text-xs text-muted">{[r.axis_label, r.failure_mode, r.where].filter(Boolean).join(' · ')}</span>
            </span>
            {r.ratio == null ? <span className="text-xs text-muted">재지 못했습니다 — {r.why}</span> : (
              <span className="flex items-center gap-3">
                <span className="relative h-4 min-w-0 flex-1 rounded bg-fg/[0.05]" aria-hidden>
                  <span className={cn('absolute inset-y-0 left-0 rounded', over ? 'bg-danger' : 'bg-primary/60')} style={{ width: `${(100 * r.ratio) / top}%` }} />
                  <span className="absolute -inset-y-1 w-0.5 bg-fg" style={{ left: `${100 / top}%` }} />
                </span>
                <span className="w-[9.5rem] shrink-0 text-right tabular-nums">
                  <span className={cn('inline-flex items-center gap-1 font-semibold', over && 'text-danger')}>{over && <TriangleAlert size={13} aria-hidden />}{share(r.ratio)}{over && ' 넘음'}</span>
                  <span className="block text-xs text-muted">{fmtVal(r.value!)} / {r.criterion.toLocaleString('en-US', { maximumFractionDigits: 6 })}{unit}</span>
                </span>
              </span>
            )}
          </li>
        )
      })}
    </ul>
  )
}

/** 런이 얼마나 왔고 얼마나 셈에 들었나 — 셋을 더하면 런 목록 */
function Runs({ o }: { o: CampaignOverview }) {
  const { listed, with_report, included } = o.counted
  const parts = [
    { name: '셈에 넣음', n: included, cls: 'bg-primary' },
    { name: '받았지만 뺌', n: with_report - included, cls: 'bg-primary/35' },
    { name: '리포트 없음', n: listed - with_report, cls: 'bg-fg/15' },
  ]
  const fixes = o.left_out.filter((x) => !o.next.some((n) => n.text.includes(x.text)))      // 할 일에 이미 적은 까닭은 되풀이하지 않는다
  return (
    <Card>
      <CardHeader className="flex items-baseline gap-2"><h2 className="text-base font-semibold">런</h2><span className="text-[13px] text-muted">목록 {listed}개</span></CardHeader>
      <CardBody className="space-y-3 text-[13px]">
        <div className="flex h-2.5 gap-0.5 overflow-hidden rounded-full" aria-hidden>
          {parts.filter((p) => p.n > 0).map((p) => <span key={p.name} className={p.cls} style={{ flexGrow: p.n }} />)}
        </div>
        <ul className="flex flex-wrap gap-x-4 gap-y-1" aria-label="런 수">
          {parts.map((p) => <li key={p.name} className="flex items-center gap-1.5"><span className={cn('h-2.5 w-2.5 rounded-sm', p.cls)} aria-hidden />{p.name} <b className="tabular-nums">{p.n}</b></li>)}
        </ul>
        {fixes.length > 0 && (
          <ul className="space-y-1.5 text-muted">
            {fixes.map((x) => <li key={x.reason}>{x.text}를 뺐습니다.{x.fix && ` ${x.fix}`}</li>)}
          </ul>
        )}
      </CardBody>
    </Card>
  )
}

function About({ campaign: c }: { campaign: Campaign }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [done, setDone] = useState<string | null>(null)
  const del = useMutation({
    mutationFn: () => deleteCampaign(c.campaign_id),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['campaigns'] })
      qc.removeQueries({ queryKey: ['campaign', c.campaign_id] })
      navigate('/campaigns', { replace: true, state: { deleted: r.name } })
    },
  })
  const fields: Array<[string, string | number | null | undefined]> = [
    ['과제', c.project], ['개발 단계', c.dev_rev], ['해석 방법', c.analysis_method], ['해석 대상', c.analysis_target],
    ['DOE 전략', c.doe_strategy], ['두께 축', c.thickness_axis], ['낙하 높이(mm)', c.drop_height_mm], ['지속 시간(ms)', c.duration_ms],
    ['충격자', c.impactor ? [c.impactor.mass_g != null && `${c.impactor.mass_g} g`, c.impactor.height_mm != null && `${c.impactor.height_mm} mm`,
      c.impactor.ke_mj != null && `${c.impactor.ke_mj} mJ`].filter(Boolean).join(' · ') : null],
    ['만든 때', fmtDate(c.created_at)], ['캠페인 id', c.campaign_id],
  ]
  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center gap-2">
        <h2 className="flex-1 text-base font-semibold">설명</h2>
        <Button size="sm" variant="outline" onClick={() => setEditing(true)}><Pencil size={13} aria-hidden /> 고치기</Button>
        <Button size="sm" variant="ghost" className="text-danger" onClick={() => setDeleting(true)}><Trash2 size={13} aria-hidden /> 지우기</Button>
      </CardHeader>
      <CardBody className="space-y-3 text-sm">
        {done && <div role="status" className="text-xs text-success">{done}</div>}
        <dl className="grid grid-cols-[7.5rem_1fr] gap-x-3 gap-y-1.5">
          {fields.filter(([, v]) => v != null && v !== '').map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-muted">{k}</dt>
              <dd className={cn('min-w-0 break-words', k === '캠페인 id' && 'mono text-xs leading-5')}>{v}</dd>
            </div>
          ))}
        </dl>
        {del.isError && <QueryError error={del.error} what="캠페인을 지우지 못했습니다" />}
      </CardBody>
      <EditDialog open={editing} campaign={c} onClose={() => setEditing(false)} onDone={(msg) => { setEditing(false); setDone(msg) }} />
      <ConfirmDialog
        open={deleting}
        danger
        title="캠페인 지우기"
        message={`「${c.name}」 캠페인을 지웁니다. 되돌릴 수 없습니다.\n런 목록 · 부품 무리 · 기준값 · 자리가 함께 지워집니다.\n런에 묶였던 리포트 · 세션 · 파일은 그대로 남고(캠페인 밖 리포트가 됩니다), 이 캠페인을 담은 보고서용 묶음의 판도 남습니다.`}
        confirmLabel="지우기"
        onCancel={() => setDeleting(false)}
        onConfirm={() => { setDeleting(false); del.mutate() }}
      />
    </Card>
  )
}

/** 무엇으로 가르나 — 건강 문턱(기본에서 바꾼 것만 짚는다) · 필수 추출 · 자동 파이프라인으로 가는 길 */
function Rules({ campaign: c, onTab }: { campaign: Campaign; onTab: GoTab }) {
  const t = c.health_thresholds
  return (
    <Card>
      <CardHeader className="flex items-center gap-2">
        <h2 className="flex-1 text-base font-semibold">판정 설정</h2>
        <Button size="sm" variant="ghost" onClick={() => onTab('settings')}>설정 <ArrowRight size={13} aria-hidden /></Button>
      </CardHeader>
      <CardBody className="space-y-3 text-sm">
        <dl className="grid grid-cols-[7.5rem_1fr] gap-x-3 gap-y-1.5">
          <dt className="text-muted">건강 문턱</dt>
          <dd className="min-w-0">
            {THRESHOLD_KEYS.map((k) => (
              <span key={k} title={THRESHOLD_INFO[k].hint} className={cn('mr-3 inline-block', t.changed.includes(k) && 'font-semibold')}>{THRESHOLD_INFO[k].label} <span className="tabular-nums">{t.values[k]}</span></span>
            ))}
            <span className="block text-xs text-muted">{t.changed.length ? '굵은 값은 이 캠페인에서 바꾼 것입니다.' : '모두 기본값입니다.'}</span>
          </dd>
          <dt className="text-muted">필수 추출</dt>
          <dd className="min-w-0 break-words">
            {c.required_extractions?.length ? c.required_extractions.map((r) => `${r.field}${r.parts ? `(파트 ${r.parts.join(', ')})` : ''}`).join(' · ')
              : <span>정하지 않았습니다 <span className="block text-xs text-muted">정하기 전에는 모든 런의 d3plot 삭제가 보류됩니다.</span></span>}
          </dd>
        </dl>
        <Link to={`/auto?campaign=${c.campaign_id}`} className="inline-block text-[13px] text-primary hover:underline">이 캠페인의 기준값으로 자동 파이프라인 판정 →</Link>
      </CardBody>
    </Card>
  )
}

function EditDialog({ open, campaign, onClose, onDone }: { open: boolean; campaign: Campaign; onClose: () => void; onDone: (msg: string) => void }) {
  const refresh = useCampaignRefresh(campaign.campaign_id)      // 두께 축을 고치면 결론의 덱 축도 바뀐다
  const [errors, setErrors] = useState<string[]>([])
  const save = useMutation({
    mutationFn: (body: Parameters<typeof updateCampaign>[1]) => updateCampaign(campaign.campaign_id, body),
    onSuccess: (r) => {
      refresh()
      onDone(r.changed.length ? `고쳤습니다 — ${r.changed.join(', ')}` : '바뀐 칸이 없습니다')
    },
  })
  const dup = conflictCampaignId(save.error)
  const close = () => { save.reset(); setErrors([]); onClose() }
  return (
    <Modal open={open} onClose={close} title="캠페인 고치기" className="max-w-2xl">
      <CampaignFieldsForm id="campaign-edit" initial={campaign} onSubmit={({ body, errors: errs }) => {
        setErrors(errs)
        if (errs.length) return
        if (!Object.keys(body).length) { setErrors(['바뀐 칸이 없습니다']); return }
        save.mutate(body)
      }}>
        {errors.length > 0 && <ul role="alert" className="list-disc pl-5 text-xs text-danger">{errors.map((e) => <li key={e}>{e}</li>)}</ul>}
        {save.isError && (dup
          ? <div role="alert" className="text-xs text-danger">같은 이름의 캠페인이 이미 있습니다 — <Link className="underline" to={`/campaigns/${dup}`} onClick={close}>그 캠페인</Link></div>
          : <QueryError error={save.error} what="고치지 못했습니다" />)}
        <div className="flex justify-end gap-2 pt-1">
          <Button type="button" variant="ghost" onClick={close}>취소</Button>
          <Button type="submit" variant="primary" disabled={save.isPending}>{save.isPending ? <Spinner /> : null} 저장</Button>
        </div>
      </CampaignFieldsForm>
    </Modal>
  )
}
