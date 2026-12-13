// 캠페인 분석 탭 — 지표 · 무리 · 두께축 · 거르기를 고르고(주소에 남는다) 각도 표 · 통계 · 봉우리(충격별) · 여유(기준값) · 구면 지도 · 부분충격 자리 · 핫스팟 자리를 본다
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Search } from 'lucide-react'
import { Badge, Button, EmptyState, FormField, Input, Select, Spinner } from '@/shared/ui/ui'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { cn } from '@/shared/lib/cn'
import { label } from '@/shared/lib/labels'
import { svgFileName } from '@/shared/lib/download'
import {
  angleStats, angleTable, getSettings, hotspotSites, MARGIN_AXES, METRICS, partMargin, peakTable, provenance, siteMapBlob, siteTable,
  sphereMapBlob, type AnalysisFilters, type Campaign, type Distribution,
} from './api'
import { MARGIN_STATUS_LABEL, num, pct } from './labels'
import { BlobImage, FilterBar, HeaderLine, Section } from './parts'

const VIEWS: Array<[string, string]> = [
  ['angles', '각도 표'], ['stats', '통계'], ['peaks', '봉우리'], ['margin', '여유'], ['sphere', '구면 지도'], ['sites', '부분충격 자리'], ['hotspots', '핫스팟 자리'],
]
const ROWS = 200

export function AnalysisTab({ campaign: c }: { campaign: Campaign }) {
  const [sp, setSp] = useSearchParams()
  const view = VIEWS.some(([k]) => k === sp.get('view')) ? sp.get('view')! : 'angles'
  const metric = sp.get('metric') || 'peak_stress'
  const groups = sp.get('groups') ?? ''
  const f: AnalysisFilters = {
    include_invalid: sp.get('inv') === '1', include_ke_jump: sp.get('kej') === '1',
    config_generation: sp.get('gen') ?? undefined, thickness_axis: sp.get('axis') ?? undefined,
  }
  const set = (patch: Record<string, string | null>) => {
    const n = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) { if (v) n.set(k, v); else n.delete(k) }
    n.delete('aoff')
    setSp(n, { replace: true })
  }
  const settings = useQuery({ queryKey: ['campaign-settings', c.campaign_id], queryFn: () => getSettings(c.campaign_id) })
  const gens = useQuery({ queryKey: ['campaign-health', c.campaign_id, 'generations'], queryFn: () => provenance(c.campaign_id, { limit: 1, offset: 0 }) })
  const defined = settings.data?.part_groups ?? []
  const picked = groups.split(',').filter(Boolean)
  const toggleGroup = (k: string) => set({ groups: (picked.includes(k) ? picked.filter((x) => x !== k) : [...picked, k]).join(',') || null })

  return (
    <div className="space-y-4">
      <Section title="보기 고르기">
        <div className="flex flex-wrap items-end gap-3">
          <FormField label="지표" className="w-56">
            <Select value={metric} onChange={(e) => set({ metric: e.target.value === 'peak_stress' ? null : e.target.value })}>
              {METRICS.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
            </Select>
          </FormField>
          <FormField label="두께 축" className="w-36" hint={`캠페인 값 ${c.thickness_axis ?? '없음(Z)'}`}>
            <Select value={f.thickness_axis ?? ''} onChange={(e) => set({ axis: e.target.value || null })}>
              <option value="">캠페인 값</option><option value="X">X</option><option value="Y">Y</option><option value="Z">Z</option>
            </Select>
          </FormField>
          <fieldset className="text-xs">
            {/* 설정을 못 받았으면 「무리 없음(all)」 으로 보이지 않게 실패를 말한다(검토 12-04) */}
            <legend className="text-xs font-medium text-muted mb-1">부품 무리{settings.isSuccess && !defined.length ? ' — 정하지 않아 모든 파트(all) 하나' : ''}</legend>
            {settings.isLoading && <Spinner />}
            {settings.isError && <QueryError error={settings.error} onRetry={() => settings.refetch()} what="부품 무리(설정)를 불러오지 못했습니다" />}
            <div className="flex flex-wrap gap-x-3 gap-y-1">
              {defined.map((g) => (
                <label key={g.group_key} className="inline-flex items-center gap-1">
                  <input type="checkbox" checked={!picked.length || picked.includes(g.group_key)} onChange={() => toggleGroup(g.group_key)} />
                  {g.label ? `${g.label}(${g.group_key})` : g.group_key}
                </label>
              ))}
              {settings.isSuccess && !defined.length && <Link to={`/campaigns/${c.campaign_id}?tab=settings`} className="text-primary hover:underline">설정 탭에서 무리 정하기 →</Link>}
            </div>
          </fieldset>
        </div>
        <FilterBar f={f} generations={gens.data?.generations.map((g) => g.config_generation) ?? []}
                   onChange={(p) => set({
                     ...('include_invalid' in p ? { inv: p.include_invalid ? '1' : null } : {}),
                     ...('include_ke_jump' in p ? { kej: p.include_ke_jump ? '1' : null } : {}),
                     ...('config_generation' in p ? { gen: p.config_generation ?? null } : {}),
                   })} />
        <nav aria-label="분석 보기" className="flex flex-wrap gap-1 pt-1">
          {VIEWS.map(([k, l]) => (
            <button key={k} type="button" aria-current={view === k ? 'page' : undefined} onClick={() => set({ view: k === 'angles' ? null : k })}
                    className={cn('rounded-full border px-3 py-1 text-xs', view === k ? 'border-primary bg-primary text-primary-fg' : 'border-border text-muted hover:text-fg')}>
              {l}
            </button>
          ))}
        </nav>
      </Section>
      <PanelBoundary name={VIEWS.find(([k]) => k === view)?.[1] ?? view} resetKey={`${view}:${sp.toString()}`}>
        {view === 'angles' && <Angles c={c} metric={metric} groups={groups} f={f} />}
        {view === 'stats' && <Stats c={c} metric={metric} groups={groups} f={f} />}
        {view === 'peaks' && <Peaks c={c} metric={metric} groups={groups} f={f} />}
        {view === 'margin' && <Margin c={c} f={f} />}
        {view === 'sphere' && <Sphere c={c} metric={metric} groups={picked.length ? picked : defined.map((g) => g.group_key)} f={f} />}
        {view === 'sites' && <Sites c={c} />}
        {view === 'hotspots' && <Hotspots c={c} f={f} />}
      </PanelBoundary>
    </div>
  )
}

type P = { c: Campaign; metric: string; groups: string; f: AnalysisFilters }

function useOffset(): [number, (o: number) => void] {
  const [sp, setSp] = useSearchParams()
  const off = Math.max(0, Number(sp.get('aoff')) || 0)
  return [off, (o) => { const n = new URLSearchParams(sp); if (o) n.set('aoff', String(o)); else n.delete('aoff'); setSp(n, { replace: true }) }]
}

function Angles({ c, metric, groups, f }: P) {
  const [offset, setOffset] = useOffset()
  const q = useQuery({
    queryKey: ['campaign-analysis', c.campaign_id, 'angles', metric, groups, f, offset],
    queryFn: () => angleTable(c.campaign_id, { metrics: metric, groups, limit: ROWS, offset, ...f }),
    placeholderData: (p) => p,
  })
  const d = q.data
  return (
    <Section title="각도 표" right={d && <span className="text-xs text-muted">두께 축 {d.thickness_axis} · 단위 {d.units[metric] || '—'}</span>}>
      {q.isLoading ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="각도 표를 불러오지 못했습니다" /> : d && (
        <>
          <HeaderLine h={d.header} />
          {!d.rows.length ? <EmptyState title="넣는 각도가 없습니다" hint="리포트를 받은 유효 런이 없습니다 — 건강 탭에서 까닭을 보거나 「제외 까닭이 있는 런도 넣기」 를 켜십시오." /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs" aria-label="각도 표">
                <thead className="text-muted">
                  <tr className="text-left border-b border-border">
                    <th className="py-1.5 pr-2">run_key · 케이스</th><th className="px-2">DOE</th><th className="px-2 text-right">pitch</th><th className="px-2 text-right">roll</th>
                    <th className="px-2">방향</th><th className="px-2">범주</th><th className="px-2 text-right">충격 수</th>
                    {d.groups.map((g) => <th key={g.group_key} className="px-2 text-right" title={g.group_key}>{g.label || g.group_key}</th>)}
                    <th className="px-2">피크 출처</th>
                  </tr>
                </thead>
                <tbody>
                  {d.rows.map((r) => (
                    <tr key={`${r.run_key}|${r.case_key}`} className="border-t border-border/60">
                      <td className="py-1 pr-2 mono break-all">{r.run_key}{r.case_key && r.case_key !== r.run_key ? <span className="text-muted"> · {r.case_key}</span> : null}</td>
                      <td className="px-2">{r.doe ?? '—'}</td>
                      <td className="px-2 text-right tabular-nums">{num(r.pitch)}</td>
                      <td className="px-2 text-right tabular-nums">{num(r.roll)}</td>
                      <td className="px-2 mono">{r.label ?? '—'}</td>
                      <td className="px-2">{r.category ?? '—'}</td>
                      <td className="px-2 text-right">{r.n_impacts ?? '—'}</td>
                      {d.groups.map((g) => {
                        const pk = r.peaks[g.group_key]?.[metric]
                        return <td key={g.group_key} className="px-2 text-right tabular-nums" title={pk?.part_id != null ? `파트 ${pk.part_id}${pk.t_peak_ms != null ? ` · ${num(pk.t_peak_ms)} ms` : ''}` : undefined}>{num(pk?.value)}</td>
                      })}
                      <td className="px-2">{r.peak_source ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination className="flex items-center gap-2" offset={offset} limit={ROWS} count={d.rows.length} total={d.matched} onChange={setOffset} />
        </>
      )}
    </Section>
  )
}

function DistRow({ name, d, unit }: { name: string; d: Distribution; unit?: string }) {
  return (
    <tr className="border-t border-border/60">
      <td className="py-1 pr-2">{name}</td>
      <td className="px-2 text-right">{d.n}</td>
      {(['min', 'p10', 'median', 'p90', 'max', 'mean'] as const).map((k) => <td key={k} className="px-2 text-right tabular-nums">{num(d[k])}</td>)}
      {unit !== undefined && <td className="px-2 text-muted">{unit}</td>}
    </tr>
  )
}
const DIST_HEAD = (first: string) => (
  <thead className="text-muted"><tr className="text-left border-b border-border">
    <th className="py-1 pr-2">{first}</th><th className="px-2 text-right">n</th><th className="px-2 text-right">최소</th><th className="px-2 text-right">p10</th>
    <th className="px-2 text-right">가운데</th><th className="px-2 text-right">p90</th><th className="px-2 text-right">최대</th><th className="px-2 text-right">평균</th>
  </tr></thead>
)

function Stats({ c, metric, groups, f }: P) {
  const q = useQuery({
    queryKey: ['campaign-analysis', c.campaign_id, 'stats', metric, groups, f],
    queryFn: () => angleStats(c.campaign_id, { metric, groups, top: 10, ...f }),
  })
  const d = q.data
  return (
    <Section title="각도 통계" right={d && <span className="text-xs text-muted">단위 {d.unit || '—'}</span>}>
      {q.isLoading ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="통계를 불러오지 못했습니다" /> : d && (
        <>
          <HeaderLine h={d.header} />
          <div className="text-xs flex flex-wrap gap-x-4">
            <span>각도 {d.stats.n}</span>
            <span>다회 충격 {d.stats.multi_impact}/{d.stats.impacts_known}{d.stats.multi_impact_ratio != null ? ` (${pct(d.stats.multi_impact_ratio)})` : ''}</span>
            <span>26 방향 덮임 {d.stats.coverage.labels_hit}/{d.stats.coverage.labels_total}</span>
          </div>
          {d.groups.map((g) => {
            const st = d.stats.groups[g.group_key]
            if (!st) return null
            return (
              <div key={g.group_key} className="space-y-2 border-t border-border pt-2">
                <h3 className="text-sm font-medium">{g.label || g.group_key} <span className="text-xs text-muted mono">{g.group_key}</span></h3>
                <div className="overflow-x-auto"><table className="w-full text-xs">{DIST_HEAD('범위')}<tbody>
                  <DistRow name="전체" d={st.distribution} />
                  {Object.entries(st.by_category).map(([k, v]) => <DistRow key={k} name={`범주 ${k}`} d={v} />)}
                </tbody></table></div>
                <div className="grid gap-3 md:grid-cols-2 text-xs">
                  {(['top', 'bottom'] as const).map((k) => (
                    <div key={k}>
                      <div className="text-muted mb-1">{k === 'top' ? '큰 각도' : '작은 각도'}</div>
                      <ol className="space-y-0.5">{st[k].map((a, i) => <li key={i} className="flex gap-2"><span className="tabular-nums w-20 text-right">{num(a.value)}</span><span className="mono">{a.label ?? '—'}</span><span className="text-muted mono truncate">{a.run_key}</span></li>)}</ol>
                    </div>
                  ))}
                </div>
                {Object.keys(st.peak_impact_counts).length > 0 && (
                  <div className="text-xs text-muted">피크가 난 충격 — {Object.entries(st.peak_impact_counts).map(([k, n]) => `${k}차 ${n}`).join(' · ')}</div>
                )}
              </div>
            )
          })}
          {d.stats.coverage.missing_labels.length > 0 && <div className="text-[11px] text-muted">맞지 않은 방향 — {d.stats.coverage.missing_labels.join(' · ')}</div>}
        </>
      )}
    </Section>
  )
}

function Peaks({ c, metric, groups, f }: P) {
  const [offset, setOffset] = useOffset()
  const q = useQuery({
    queryKey: ['campaign-analysis', c.campaign_id, 'peaks', metric, groups, f, offset],
    queryFn: () => peakTable(c.campaign_id, { metric, groups, limit: ROWS, offset, ...f }),
    placeholderData: (p) => p,
  })
  const d = q.data
  return (
    <Section title="각도별 봉우리" right={d && <span className="text-xs text-muted">단위 {d.unit || '—'}</span>}>
      {q.isLoading ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="봉우리 표를 불러오지 못했습니다" /> : d && (
        <>
          <HeaderLine h={d.header} />
          {!d.peaks.length ? <EmptyState title="봉우리가 없습니다" /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs" aria-label="봉우리 표">
                <thead className="text-muted"><tr className="text-left border-b border-border">
                  <th className="py-1 pr-2">run_key</th><th className="px-2">무리</th><th className="px-2 text-right">값</th><th className="px-2 text-right">파트</th>
                  <th className="px-2 text-right">시각 ms</th><th className="px-2 text-right">충격 차수</th><th className="px-2 text-right">그 충격 KE 비</th><th className="px-2 text-right">충격 수</th><th className="px-2">출처</th>
                </tr></thead>
                <tbody>
                  {d.peaks.map((p, i) => (
                    <tr key={i} className="border-t border-border/60">
                      <td className="py-1 pr-2 mono break-all">{p.run_key}</td><td className="px-2">{p.group_key}</td>
                      <td className="px-2 text-right tabular-nums">{num(p.value)}</td><td className="px-2 text-right">{p.part_id ?? '—'}</td>
                      <td className="px-2 text-right tabular-nums">{num(p.t_peak_ms)}</td><td className="px-2 text-right">{p.peak_impact ?? '—'}</td>
                      <td className="px-2 text-right tabular-nums">{num(p.ke_frac_at_impact)}</td><td className="px-2 text-right">{p.n_impacts ?? '—'}</td>
                      <td className="px-2">{p.peak_source ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination className="flex items-center gap-2" offset={offset} limit={ROWS} count={d.peaks.length} total={d.matched} onChange={setOffset} />
          <details className="text-xs">
            <summary className="cursor-pointer text-muted">충격 구간별({d.impacts.length}) — 만드는 쪽이 런 목록의 impacts 로 보낸 것</summary>
            {!d.impacts.length ? <div className="text-muted mt-1">충격 구간을 받은 런이 없습니다.</div> : (
              <table className="w-full mt-1"><thead className="text-muted"><tr className="text-left"><th>run_key</th><th>충격</th><th className="text-right">시작 ms</th><th className="text-right">끝 ms</th><th className="text-right">KE 비</th><th>무리</th><th className="text-right">그 충격의 피크</th></tr></thead>
                <tbody>{d.impacts.map((x, i) => <tr key={i} className="border-t border-border/60"><td className="mono">{x.run_key}</td><td>{x.impact}</td><td className="text-right">{num(x.t_start_ms)}</td><td className="text-right">{num(x.t_end_ms)}</td><td className="text-right">{num(x.ke_frac)}</td><td>{x.group_key}</td><td className="text-right">{num(x.value)}</td></tr>)}</tbody>
              </table>
            )}
          </details>
        </>
      )}
    </Section>
  )
}

function Margin({ c, f }: { c: Campaign; f: AnalysisFilters }) {
  const [axis, setAxis] = useState('')
  const q = useQuery({ queryKey: ['campaign-analysis', c.campaign_id, 'margin', axis, f], queryFn: () => partMargin(c.campaign_id, { metric_axis: axis, ...f }) })
  const d = q.data
  return (
    <Section title="부품 여유(기준값 대비)" right={
      <FormField label="지표 축" className="w-56">
        <Select value={axis} onChange={(e) => setAxis(e.target.value)}>
          <option value="">기준값에 있는 축 모두</option>
          {MARGIN_AXES.map((a) => <option key={a.key} value={a.key}>{a.label}{a.unit ? `(${a.unit})` : ''}</option>)}
        </Select>
      </FormField>
    }>
      <p className="text-xs text-muted">기준값은 캠페인의 기준값 묶음만 씁니다(리포트의 항복값은 쓰지 않습니다). 비 = 각도 최댓값 / 기준값, 넘은 비율 = 기준 이상인 각도의 비율.</p>
      {q.isLoading ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="여유를 불러오지 못했습니다" /> : d && (
        <>
          <HeaderLine h={d.header} />
          {!d.rows.length ? <EmptyState title="기준값이 없습니다" hint="설정 탭에서 기준값을 두거나 지표 축을 고르십시오." /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs" aria-label="여유 표">
                <thead className="text-muted"><tr className="text-left border-b border-border">
                  <th className="py-1 pr-2">대상</th><th className="px-2">지표 축</th><th className="px-2">고장모드</th><th className="px-2 text-right">각도 수</th><th className="px-2 text-right">최댓값</th>
                  <th className="px-2 text-right">가운데</th><th className="px-2 text-right">기준값</th><th className="px-2 text-right">비</th><th className="px-2 text-right">가운데 비</th><th className="px-2 text-right">넘은 비율</th><th className="px-2">상태</th>
                </tr></thead>
                <tbody>
                  {d.rows.map((r, i) => {
                    const over = (r.ratio ?? 0) >= 1
                    return (
                      <tr key={i} className="border-t border-border/60">
                        <td className="py-1 pr-2">{r.target.part_id != null ? `파트 ${r.target.part_id}` : `무리 ${r.target.group_key}`}{r.label ? <span className="text-muted"> · {r.label}</span> : null}</td>
                        <td className="px-2">{label(Object.fromEntries(MARGIN_AXES.map((a) => [a.key, a.label])), r.metric_axis)}</td>
                        <td className="px-2">{r.failure_mode ?? '—'}</td>
                        <td className="px-2 text-right">{r.n ?? '—'}</td>
                        <td className="px-2 text-right tabular-nums">{num(r.value)}{r.unit ? ` ${r.unit}` : ''}</td>
                        <td className="px-2 text-right tabular-nums">{num(r.median)}</td>
                        <td className="px-2 text-right tabular-nums">{num(r.criterion)}</td>
                        <td className={cn('px-2 text-right tabular-nums', over && 'text-danger font-medium')}>{num(r.ratio, 3)}</td>
                        <td className="px-2 text-right tabular-nums">{num(r.median_ratio, 3)}</td>
                        <td className="px-2 text-right">{pct(r.exceed_ratio)}</td>
                        <td className="px-2"><Badge tone={r.status === 'ok' ? (over ? 'failed' : 'succeeded') : 'default'} title={r.status}>{label(MARGIN_STATUS_LABEL, r.status)}</Badge></td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </Section>
  )
}

function Sphere({ c, metric, groups, f }: { c: Campaign; metric: string; groups: string[]; f: AnalysisFilters }) {
  const [group, setGroup] = useState(groups[0] ?? '')
  const [center, setCenter] = useState(true)
  return (
    <Section title="구면 위험도 지도" right={
      <div className="flex items-end gap-3 text-xs">
        {groups.length > 1 && (
          <FormField label="무리" className="w-40">
            <Select value={group} onChange={(e) => setGroup(e.target.value)}>{groups.map((g) => <option key={g} value={g}>{g}</option>)}</Select>
          </FormField>
        )}
        <label className="inline-flex items-center gap-1.5 pb-2"><input type="checkbox" checked={center} onChange={(e) => setCenter(e.target.checked)} /> 센 띠를 가운데로</label>
      </div>
    }>
      <p className="text-xs text-muted">각도 값을 두께 틀의 경위도 격자로 보간한 Mollweide 지도입니다(가까운 8 방향 · 1/θ² 가중). 점은 실제 각도입니다.</p>
      <BlobImage queryKey={['campaign-analysis', c.campaign_id, 'sphere-svg', metric, group, center, f]} alt="구면 위험도 지도"
                 load={() => sphereMapBlob(c.campaign_id, { metric, group, center, ...f })}
                 download={svgFileName([c.name || c.campaign_id, '구면위험도', metric, group])} />
    </Section>
  )
}

function Sites({ c }: { c: Campaign }) {
  const [metric, setMetric] = useState('')
  const [part, setPart] = useState('')
  const q = useQuery({ queryKey: ['campaign-analysis', c.campaign_id, 'sites'], queryFn: () => siteTable(c.campaign_id) })
  const d = q.data
  const metricsSeen = [...new Set((d?.rows ?? []).flatMap((r) => r.metrics.map((m) => m.metric)))]
  return (
    <div className="space-y-4">
      <Section title="부분충격 자리 표" right={<Link to={`/campaigns/${c.campaign_id}?tab=settings`} className="text-xs text-primary hover:underline">자리는 설정 탭에서 →</Link>}>
        {q.isLoading ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="자리 표를 불러오지 못했습니다" /> : d && (
          !d.rows.length ? <EmptyState title="자리가 없습니다" hint="부분충격 캠페인이면 설정 탭의 「부분충격 자리」 에 자리 표를 올리십시오." /> : (
            <>
              <div className="text-xs" role="status">
                자리 {d.coverage.sites} · 결과 있음 {d.coverage.with_results} · 결과 없음 {d.coverage.missing.length}
                {' · '}면 {Object.entries(d.coverage.by_face).map(([k, n]) => `${k} ${n}`).join(' · ')}
                {d.coverage.warning && <div className="text-warning">{d.coverage.warning}</div>}
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs" aria-label="자리 표">
                  <thead className="text-muted"><tr className="text-left border-b border-border">
                    <th className="py-1 pr-2">자리</th><th className="px-2">면</th><th className="px-2 text-right">x mm</th><th className="px-2 text-right">y mm</th><th className="px-2">받침</th>
                    <th className="px-2">런</th><th className="px-2">값 출처</th><th className="px-2">지표</th><th className="px-2 text-right">가장 큰 비</th>
                  </tr></thead>
                  <tbody>
                    {d.rows.map((r) => (
                      <tr key={r.site_id} className="border-t border-border/60 align-top">
                        <td className="py-1 pr-2 mono">{r.site_id}</td><td className="px-2">{r.face ?? '—'}</td>
                        <td className="px-2 text-right">{num(r.x_mm)}</td><td className="px-2 text-right">{num(r.y_mm)}</td>
                        <td className="px-2">{r.under_category ?? '—'}</td><td className="px-2 mono">{r.run_key ?? '—'}</td>
                        <td className="px-2">{r.source === 'site_metrics' ? '받은 자리 지표' : r.source === 'run_report' ? '런 리포트' : '—'}</td>
                        <td className="px-2">{r.metrics.slice(0, 4).map((m, i) => <div key={i}>{m.part} · {m.metric} {num(m.value)}{m.ratio != null ? ` (비 ${num(m.ratio, 3)})` : ''}</div>)}{r.metrics.length > 4 ? <div className="text-muted">외 {r.metrics.length - 4}</div> : null}</td>
                        <td className={cn('px-2 text-right tabular-nums', (r.max_ratio ?? 0) >= 1 && 'text-danger')}>{num(r.max_ratio, 3)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )
        )}
      </Section>
      {!!d?.rows.length && (
        <Section title="부분충격 자리 지도" right={
          <div className="flex items-end gap-3">
            <FormField label="칠할 지표" className="w-48">
              <Select value={metric} onChange={(e) => setMetric(e.target.value)}>
                <option value="">가장 큰 기준 대비 비</option>
                {metricsSeen.map((m) => <option key={m} value={m}>{m}</option>)}
              </Select>
            </FormField>
            {metric && <FormField label="부품(비우면 최댓값)" className="w-32"><Input value={part} onChange={(e) => setPart(e.target.value)} /></FormField>}
          </div>
        }>
          <BlobImage queryKey={['campaign-analysis', c.campaign_id, 'site-svg', metric, part]} alt="부분충격 자리 지도"
                     load={() => siteMapBlob(c.campaign_id, { metric, part })}
                     download={svgFileName([c.name || c.campaign_id, '부분충격자리', metric || 'max_ratio', metric ? part : null])} />
        </Section>
      )}
    </div>
  )
}

function Hotspots({ c, f }: { c: Campaign; f: AnalysisFilters }) {
  const [form, setForm] = useState({ part_id: '', criterion: '', radius: '', dx: '', dy: '', dz: '' })
  const [asked, setAsked] = useState<null | { part_id: number; criterion?: string; radius_mm?: number; dx?: number; dy?: number; dz?: number }>(null)
  const [err, setErr] = useState<string | null>(null)
  const q = useQuery({
    queryKey: ['campaign-analysis', c.campaign_id, 'hotspots', asked, f],
    queryFn: () => hotspotSites(c.campaign_id, { ...asked!, ...f }),
    enabled: !!asked, retry: false,
  })
  const submit = () => {
    const pid = Number(form.part_id)
    if (!Number.isInteger(pid) || pid <= 0) { setErr('파트 id 는 양의 정수입니다'); return }
    const off = [form.dx, form.dy, form.dz].map((x) => x.trim())
    if (off.some(Boolean) && !off.every(Boolean)) { setErr('이동값 dx · dy · dz 는 셋 다 주거나 비우십시오(비우면 캠페인 값)'); return }
    const n = (t: string) => (t.trim() ? Number(t) : undefined)
    if ([form.radius, ...off].some((t) => t.trim() && !Number.isFinite(Number(t)))) { setErr('반경 · 이동값은 수입니다'); return }
    setErr(null)
    setAsked({ part_id: pid, criterion: form.criterion.trim() || undefined, radius_mm: n(form.radius), dx: n(form.dx), dy: n(form.dy), dz: n(form.dz) })
  }
  const d = q.data
  const fld = (k: keyof typeof form) => ({ value: form[k], onChange: (e: { target: { value: string } }) => setForm((o) => ({ ...o, [k]: e.target.value })) })
  return (
    <Section title="캠페인 핫스팟 자리">
      <p className="text-xs text-muted">넣은 런의 핫스팟 군집(그 파트)을 덱 틀(결과 틀 + 이동값)로 옮겨 반경 안에서 묶습니다. 이동값을 비우면 캠페인의 이동값(설정 탭)을 씁니다.</p>
      <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); submit() }}>
        <FormField label="파트 id *" className="w-28"><Input type="number" min={1} {...fld('part_id')} /></FormField>
        <FormField label="판정 기준(여럿이면)" className="w-40"><Input {...fld('criterion')} placeholder="max_shear" /></FormField>
        <FormField label="묶음 반경 mm" className="w-32"><Input type="number" step="any" {...fld('radius')} placeholder="자동" /></FormField>
        <FormField label="dx" className="w-24"><Input type="number" step="any" {...fld('dx')} /></FormField>
        <FormField label="dy" className="w-24"><Input type="number" step="any" {...fld('dy')} /></FormField>
        <FormField label="dz" className="w-24"><Input type="number" step="any" {...fld('dz')} /></FormField>
        <Button type="submit" variant="primary"><Search size={14} aria-hidden /> 자리 묶기</Button>
      </form>
      {err && <div role="alert" className="text-xs text-danger">{err}</div>}
      {asked && (q.isLoading ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="핫스팟 자리를 묶지 못했습니다" /> : d && (
        <>
          <HeaderLine h={d.header} />
          <div className="text-xs flex flex-wrap gap-x-4">
            <span>군집 {d.n_clusters} → 자리 {d.sites.length}</span><span>반경 {num(d.radius_mm)} mm</span>
            <span>이동값 ({d.frame_offset.dx}, {d.frame_offset.dy}, {d.frame_offset.dz}) · {d.frame_offset.source === 'query' ? '이 칸' : d.frame_offset.source === 'campaign' ? '캠페인 값' : '없음'}</span>
            {d.criterion && <span>기준 {d.criterion}</span>}
            <span>bbox 포함 {d.bbox_containment.ratio != null ? pct(d.bbox_containment.ratio) : '못 잼'}</span>
          </div>
          {d.warnings.map((w) => <div key={w} role="alert" className="text-xs text-warning">{w}</div>)}
          {d.bbox_containment.note && <div className="text-[11px] text-muted">{d.bbox_containment.note}</div>}
          {!d.sites.length ? <EmptyState title="묶을 군집이 없습니다" hint="그 파트의 핫스팟 군집을 가진 리포트가 없습니다." /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs" aria-label="핫스팟 자리">
                <thead className="text-muted"><tr className="text-left border-b border-border">
                  <th className="py-1 pr-2">자리</th><th className="px-2">덱 중심(x, y, z)</th><th className="px-2 text-right">군집</th><th className="px-2 text-right">각도</th>
                  <th className="px-2 text-right">최대 응력(가운데 · 최대)</th><th className="px-2">대표 각도</th>
                </tr></thead>
                <tbody>
                  {d.sites.map((s) => (
                    <tr key={s.site} className="border-t border-border/60">
                      <td className="py-1 pr-2">{s.site}</td><td className="px-2 mono">{s.center_deck.map((x) => num(x)).join(', ')}</td>
                      <td className="px-2 text-right">{s.n_clusters}</td><td className="px-2 text-right">{s.n_angles}</td>
                      <td className="px-2 text-right tabular-nums">{num(s.stress_max_distribution.median)} · {num(s.stress_max_distribution.max)}</td>
                      <td className="px-2">{s.representative ? <>{s.representative.report_id ? <Link to={`/reports/${s.representative.report_id}?tab=hotspots`} className="text-primary hover:underline mono">{s.representative.run_key}</Link> : <span className="mono">{s.representative.run_key}</span>} · {num(s.representative.stress_max)}</> : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      ))}
    </Section>
  )
}
