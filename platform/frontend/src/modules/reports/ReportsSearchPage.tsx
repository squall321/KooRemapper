// 리포트 찾기 /reports — 세션을 건너 조건으로 찾는다(GET /reports · 거르기 값은 /reports/facets). 거르기 · 쪽 · 고른 리포트는 주소에 남고, 고른 것을 나란히 비교한다
import { useEffect, useMemo, useState } from 'react'
import type { InputHTMLAttributes } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowDownWideNarrow, ArrowUpNarrowWide, GitCompare, Shapes, SlidersHorizontal, X } from 'lucide-react'
import { Badge, Button, Card, CardBody, EmptyState, FormField, Input, Select, Spinner, buttonClass } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { SeverityBadge } from '@/shared/components/Labels'
import { REPORT_KIND_LABEL, label } from '@/shared/lib/labels'
import { doeName } from './units'
import { fmtDate } from '@/shared/lib/cn'
import { FIND_KEYS, findReports, reportFacets, type FacetValue, type FindFilters, type ImagesUsed, type ReportRow } from './api'

const LIMIT = 50
export const COMPARE_MAX = 8
const SEVERITY_OPTS: [string, string][] = [['', '모두'], ['CRITICAL', '위험'], ['WARNING', '경고 이상'], ['INFO', '정보(최고 심각도가 정보)']]
const SORTS: [string, string][] = [['created_at', '반입 시각'], ['worst_stress', '최악 응력'], ['worst_g', '최악 G'], ['drop_height', '낙하 높이']]
// 「더 거르기」 안의 칸 — 하나라도 차 있으면 처음부터 펼쳐 둔다
const MORE_KEYS = ['variation', 'focus', 'doe_strategy', 'scenario_type', 'drop_height', 'min_worst_stress', 'min_worst_g', 'has_part',
  'since', 'until', 'external_job_key'] as const

/** 런마다 쓴 SIF 한 줄 요약 — 「post v52 · lsdyna R13 · 런 160/162」 */
export function imagesUsedText(u: ImagesUsed | null | undefined): string | null {
  if (!u) return null
  const roles = Object.entries(u.sif ?? {}).map(([role, vs]) => `${role} ${(vs ?? []).map((v) => v.version || (v.sha256 ?? '').slice(0, 8) || '?').join('/')}`)
  if (u.runs?.listed != null) roles.push(`런 ${u.runs.read ?? '?'}/${u.runs.listed}`)
  return roles.length ? roles.join(' · ') : null
}

/** 리포트 이름 — 라벨 · 과제 · id 차례 */
export function reportTitle(r: { label?: string | null; project_name?: string | null; id: string }): string {
  return r.label || r.project_name || r.id
}

/** 날짜 칸(YYYY-MM-DD, 이 브라우저 시각) → 서버가 읽는 ISO(시간대 포함). 끝 날은 그날 끝까지. */
function dayIso(d: string, end: boolean): string {
  const t = new Date(`${d}T${end ? '23:59:59.999' : '00:00:00'}`)
  return Number.isNaN(t.getTime()) ? d : t.toISOString()
}

/** 친 뒤 잠깐 기다렸다 올리는 칸 — 글자마다 묻지 않는다. 바깥 값(주소)이 바뀌면 따라간다. */
function LazyInput({ value, onCommit, ...rest }: { value: string; onCommit: (v: string) => void } & Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange'>) {
  const [text, setText] = useState(value)
  useEffect(() => { setText(value) }, [value])
  useEffect(() => {
    if (text === value) return
    const t = setTimeout(() => onCommit(text), 400)
    return () => clearTimeout(t)
  }, [text]) // eslint-disable-line react-hooks/exhaustive-deps
  return <Input value={text} onChange={(e) => setText(e.target.value)} {...rest} />
}

// id — FormField 가 넘기는 이름표 짝(받아 칸에 달지 않으면 이름표가 칸에 닿지 않는다)
function FacetSelect({ id, value, onChange, values, fmt }: {
  id?: string; value: string; onChange: (v: string) => void; values?: FacetValue<string | number>[]; fmt?: (v: string) => string
}) {
  // 주소에 있는 값이 facet 에 없어도(오타 · 지워진 값) 칸에서 사라지지 않게
  const has = (values ?? []).some((f) => String(f.value) === value)
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">모두</option>
      {value && !has && <option value={value}>{fmt ? fmt(value) : value} (0)</option>}
      {(values ?? []).map((f) => <option key={String(f.value)} value={String(f.value)}>{fmt ? fmt(String(f.value)) : String(f.value)} ({f.count})</option>)}
    </Select>
  )
}

export function ReportsSearchPage() {
  const [sp, setSp] = useSearchParams()
  const navigate = useNavigate()
  const get = (k: string) => sp.get(k) ?? ''
  const offset = Math.max(0, Number(sp.get('offset')) || 0)
  const set = (patch: Record<string, string | number | null>, keepOffset = false) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === '' || (k === 'offset' && v === 0) || (k === 'sort' && v === 'created_at') || (k === 'order' && v === 'desc')) next.delete(k)
      else next.set(k, String(v))
    }
    if (!keepOffset && !('offset' in patch)) next.delete('offset')
    setSp(next, { replace: true })
  }
  const filters: FindFilters = useMemo(() => {
    const f: FindFilters = {}
    for (const k of FIND_KEYS) { const v = sp.get(k); if (v) f[k] = v }
    if (f.since) f.since = dayIso(f.since, false)
    if (f.until) f.until = dayIso(f.until, true)
    return f
  }, [sp])
  const sel = useMemo(() => (sp.get('sel') ?? '').split(',').filter(Boolean), [sp])
  const setSel = (ids: string[]) => set({ sel: ids.join(',') || null }, true)
  const filtered = FIND_KEYS.some((k) => k !== 'sort' && k !== 'order' && !!sp.get(k))
  const [more, setMore] = useState(() => MORE_KEYS.some((k) => !!sp.get(k)))

  const facets = useQuery({ queryKey: ['report-facets'], queryFn: reportFacets, staleTime: 60_000 })
  const found = useQuery({
    queryKey: ['report-find', filters, offset],
    queryFn: () => findReports(filters, LIMIT, offset),
    placeholderData: (prev) => prev,
  })
  const rows = found.data?.items ?? []
  // 다음 쪽이 없으면 전체 수를 안다(이 쪽 끝) — 있으면 모른다(서버가 전체 수를 주지 않는다)
  const total = found.data && !found.data.more ? offset + rows.length : null
  const order = get('order') || 'desc'
  const kindsOfSel = new Set(rows.filter((r) => sel.includes(r.id)).map((r) => r.kind))

  const toggle = (id: string) => setSel(sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id].slice(-COMPARE_MAX))
  const pageIds = rows.map((r) => r.id)
  const allOnPage = pageIds.length > 0 && pageIds.every((id) => sel.includes(id))

  return (
    <div>
      <PageHeader title="리포트 찾기"
                  desc="세션을 건너 낙하 · 충격 리포트를 찾습니다 — 내 것 · 같은 그룹이 공유한 것. 거르기는 주소에 남아 링크로 건넬 수 있고, 둘 이상 고르면 나란히 비교합니다."
                  actions={<Link to="/reports/cae" className={buttonClass('outline')}><Shapes size={15} aria-hidden /> 해석 온톨로지 찾기</Link>} />

      <Card className="mb-4">
        <CardBody className="space-y-3">
          <div className="flex flex-wrap items-end gap-3">
            <FormField label="찾는 글(라벨 · 과제)" className="w-64 max-w-full">
              <LazyInput type="search" value={get('q')} onCommit={(v) => set({ q: v })} placeholder="예 S26 · camera" />
            </FormField>
            <FormField label="종류" className="w-40">
              <FacetSelect value={get('kind')} onChange={(v) => set({ kind: v })} values={facets.data?.kind} fmt={(v) => label(REPORT_KIND_LABEL, v)} />
            </FormField>
            <FormField label="과제" className="w-48">
              <FacetSelect value={get('project')} onChange={(v) => set({ project: v })} values={facets.data?.project} />
            </FormField>
            <FormField label="개발 단계" className="w-32">
              <FacetSelect value={get('dev_rev')} onChange={(v) => set({ dev_rev: v })} values={facets.data?.dev_rev} />
            </FormField>
            <FormField label="최고 심각도" className="w-48">
              <Select value={get('severity')} onChange={(e) => set({ severity: e.target.value })}>
                {SEVERITY_OPTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
            </FormField>
            <FormField label="차례" className="w-36">
              <Select value={get('sort') || 'created_at'} onChange={(e) => set({ sort: e.target.value })}>
                {SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </Select>
            </FormField>
            <Button variant="outline" onClick={() => set({ order: order === 'desc' ? 'asc' : 'desc' })}
                    aria-label={order === 'desc' ? '큰 것 · 최근 것부터(바꾸기)' : '작은 것 · 오래된 것부터(바꾸기)'}>
              {order === 'desc' ? <ArrowDownWideNarrow size={15} aria-hidden /> : <ArrowUpNarrowWide size={15} aria-hidden />}
              {order === 'desc' ? '큰 것부터' : '작은 것부터'}
            </Button>
            <Button variant="ghost" onClick={() => setMore((v) => !v)} aria-expanded={more}>
              <SlidersHorizontal size={15} aria-hidden /> 더 거르기
            </Button>
            {filtered && (
              <Button variant="ghost" onClick={() => setSp(sel.length ? new URLSearchParams({ sel: sel.join(',') }) : new URLSearchParams(), { replace: true })}>
                <X size={15} aria-hidden /> 거르기 풀기
              </Button>
            )}
          </div>
          {more && (
            <div className="flex flex-wrap items-end gap-3 border-t border-border pt-3">
              <FormField label="설계안" className="w-36">
                <FacetSelect value={get('variation')} onChange={(v) => set({ variation: v })} values={facets.data?.design_variation} />
              </FormField>
              <FormField label="초점" className="w-40">
                <FacetSelect value={get('focus')} onChange={(v) => set({ focus: v })} values={facets.data?.focus} />
              </FormField>
              <FormField label="방향 컨셉" className="w-44">
                <FacetSelect value={get('doe_strategy')} onChange={(v) => set({ doe_strategy: v })} values={facets.data?.doe_strategy} />
              </FormField>
              <FormField label="조건 종류" className="w-44">
                <FacetSelect value={get('scenario_type')} onChange={(v) => set({ scenario_type: v })} values={facets.data?.scenario_type} />
              </FormField>
              <FormField label="낙하 높이(mm)" className="w-36">
                <FacetSelect value={get('drop_height')} onChange={(v) => set({ drop_height: v })} values={facets.data?.drop_height} />
              </FormField>
              <FormField label="높이 허용(± mm)" className="w-32">
                <LazyInput type="number" min={0} step="any" value={get('height_tol')} onCommit={(v) => set({ height_tol: v })} placeholder="기본 1" />
              </FormField>
              <FormField label="최악 응력 하한(MPa)" className="w-40">
                <LazyInput type="number" step="any" value={get('min_worst_stress')} onCommit={(v) => set({ min_worst_stress: v })} />
              </FormField>
              <FormField label="최악 G 하한" className="w-32">
                <LazyInput type="number" step="any" value={get('min_worst_g')} onCommit={(v) => set({ min_worst_g: v })} />
              </FormField>
              <FormField label="이 파트를 가진 것(이름 그대로)" className="w-56">
                <LazyInput value={get('has_part')} onCommit={(v) => set({ has_part: v })} placeholder="예 BATTERY" />
              </FormField>
              <FormField label="반입 시작일" className="w-40">
                <Input type="date" value={get('since')} onChange={(e) => set({ since: e.target.value })} />
              </FormField>
              <FormField label="반입 끝날" className="w-40">
                <Input type="date" value={get('until')} onChange={(e) => set({ until: e.target.value })} />
              </FormField>
              <FormField label="외부 잡 키(stcx:<Slurm 잡 번호>)" className="w-56">
                <LazyInput value={get('external_job_key')} onCommit={(v) => set({ external_job_key: v })} placeholder="stcx:4242" />
              </FormField>
            </div>
          )}
          {facets.isError && <QueryError error={facets.error} onRetry={() => facets.refetch()} what="거르기 값(facet)을 불러오지 못했습니다 — 칸은 그대로 쓸 수 있습니다" />}
        </CardBody>
      </Card>

      {sel.length > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-2 rounded-md border border-primary/40 bg-primary/10 px-3 py-2 text-sm" role="status">
          <span>고른 리포트 {sel.length}개{sel.length >= COMPARE_MAX ? ` — 비교는 ${COMPARE_MAX}개까지` : ''}</span>
          {kindsOfSel.size > 1 && <span className="text-xs text-warning">종류가 섞였습니다 — 다른 시험일 수 있습니다</span>}
          <span className="flex-1" />
          <Button size="sm" variant="primary" disabled={sel.length < 2} onClick={() => navigate(`/reports/compare?ids=${sel.join(',')}`)}
                  title={sel.length < 2 ? '둘 이상 고르십시오' : undefined}>
            <GitCompare size={14} aria-hidden /> 나란히 비교
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setSel([])}>고르기 풀기</Button>
        </div>
      )}

      {found.isLoading ? (
        <div className="p-10 text-center"><Spinner /></div>
      ) : found.isError ? (
        <QueryError error={found.error} onRetry={() => found.refetch()} what="리포트를 찾지 못했습니다" />
      ) : !rows.length ? (
        filtered || offset
          ? <EmptyState title="걸리는 리포트가 없습니다" hint="거르기를 풀거나 넓혀 보십시오." />
          : <EmptyState title="볼 수 있는 리포트가 없습니다" hint="세션 화면의 「리포트」 에 리포트 HTML 을 올리면 여기서 찾을 수 있습니다." />
      ) : (
        <>
          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-muted">
                <tr className="text-left border-b border-border">
                  <th className="px-3 py-2 w-8">
                    <input type="checkbox" aria-label="이 쪽 모두 고르기" checked={allOnPage}
                           onChange={() => setSel(allOnPage ? sel.filter((x) => !pageIds.includes(x)) : [...new Set([...sel, ...pageIds])].slice(-COMPARE_MAX))} />
                  </th>
                  <th className="px-2 py-2">종류</th>
                  <th className="px-2 py-2">리포트</th>
                  <th className="px-2 py-2">과제 · 단계</th>
                  <th className="px-2 py-2">방향 컨셉</th>
                  <th className="px-2 py-2 text-right">높이(mm)</th>
                  <th className="px-2 py-2 text-right">최악 응력</th>
                  <th className="px-2 py-2">최고 심각도</th>
                  <th className="px-2 py-2 text-right">케이스</th>
                  <th className="px-2 py-2">반입</th>
                  <th className="whitespace-nowrap px-2 py-2">쓴 이미지</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => <Row key={r.id} r={r} picked={sel.includes(r.id)} onPick={() => toggle(r.id)} />)}
              </tbody>
            </table>
          </Card>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Pagination className="flex items-center gap-2" offset={offset} limit={LIMIT} count={rows.length}
                        total={total} onChange={(o) => set({ offset: o }, true)} />
            {found.data?.more && <span className="text-xs text-muted">다음 쪽이 더 있습니다(서버는 전체 수를 세지 않습니다)</span>}
            {found.isFetching && <Spinner className="text-muted" />}
          </div>
        </>
      )}
    </div>
  )
}

function Row({ r, picked, onPick }: { r: ReportRow; picked: boolean; onPick: () => void }) {
  const em = r.eng_meta ?? {}
  const proj = em.project ?? r.project_name
  const rev = em.dev_revision?.code
  const img = imagesUsedText(r.images_used)
  return (
    <tr className={picked ? 'border-t border-border bg-primary/5' : 'border-t border-border'}>
      <td className="px-3 py-2">
        <input type="checkbox" checked={picked} onChange={onPick} aria-label={`${reportTitle(r)} 비교에 고르기`} />
      </td>
      <td className="px-2 py-2"><Badge tone="running" title={r.kind} className="whitespace-nowrap">{label(REPORT_KIND_LABEL, r.kind)}</Badge></td>
      <td className="min-w-[9rem] max-w-[16rem] px-2 py-2">
        <Link to={`/reports/${r.id}`} className="font-medium hover:text-primary hover:underline break-words">{reportTitle(r)}</Link>
        {r.focus && <div className="text-xs text-muted">초점 {r.focus}</div>}
      </td>
      <td className="px-2 py-2 text-xs">{proj ?? '—'}{rev ? <span className="text-muted"> · {rev}</span> : null}</td>
      <td className="px-2 py-2 text-xs" title={r.doe_strategy ?? undefined}>{r.doe_strategy ? doeName(r.doe_strategy) : '—'}{r.scenario_type ? <div className="text-muted">{r.scenario_type}</div> : null}</td>
      <td className="px-2 py-2 text-right tabular-nums">{r.drop_height?.toLocaleString('en-US') ?? '—'}</td>
      <td className="px-2 py-2 text-right tabular-nums">{r.worst_stress == null ? '—' : <>{r.worst_stress.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} <span className="text-xs text-muted">{r.stress_unit ?? 'MPa'}</span></>}</td>
      <td className="px-2 py-2">{r.max_severity ? <SeverityBadge severity={r.max_severity} /> : <span className="text-muted">—</span>}</td>
      <td className="px-2 py-2 text-right tabular-nums">{r.n_cases}</td>
      <td className="px-2 py-2 text-xs text-muted whitespace-nowrap">{fmtDate(r.created_at)}</td>
      <td className="px-2 py-2 text-xs text-muted max-w-[14rem] truncate" title={img ? JSON.stringify(r.images_used) : '후처리 예약이 런 폴더의 provenance.json 을 읽은 리포트에만 있습니다'}>
        {img ?? '—'}
      </td>
    </tr>
  )
}
