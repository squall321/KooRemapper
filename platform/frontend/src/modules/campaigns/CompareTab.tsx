// 캠페인 비교 탭 — 리비전 비교(이 캠페인 → 다른 캠페인 · 파트 짝 표 올리기/열기 · 지표 · 각도 맞춤)와 설정 쌍 비교(옛 · 새 설정 세대 · 쌍 규칙 판정). 고른 것은 주소에 남는다
import { useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { FileUp, GitCompare, Upload } from 'lucide-react'
import { Badge, Button, EmptyState, FormField, Input, Select, Spinner, Textarea } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { label } from '@/shared/lib/labels'
import {
  compareCampaigns, configPairs, getPartMap, getSettings, importPartMap, listCampaigns, METRICS, provenance, type Campaign,
} from './api'
import { parsePartMap } from './parse'
import { num, PAIRS_VERDICT_LABEL, PAIRS_VERDICT_TONE, SIZE_LABEL } from './labels'
import { HeaderLine, Section } from './parts'

export function CompareTab({ campaign: c }: { campaign: Campaign }) {
  return (
    <div className="space-y-4">
      <PanelBoundary name="리비전 비교"><Revision campaign={c} /></PanelBoundary>
      <PanelBoundary name="설정 쌍 비교"><ConfigPairsView campaign={c} /></PanelBoundary>
    </div>
  )
}

function useParam(k: string): [string, (v: string | null) => void] {
  const [sp, setSp] = useSearchParams()
  return [sp.get(k) ?? '', (v) => { const n = new URLSearchParams(sp); if (v) n.set(k, v); else n.delete(k); setSp(n, { replace: true }) }]
}

function Revision({ campaign: c }: { campaign: Campaign }) {
  const [b, setB] = useParam('b')
  const [map, setMap] = useParam('map')
  const [metric, setMetric] = useParam('cmetric')
  const [match, setMatch] = useParam('match')
  const [tol, setTol] = useState('5')
  const [asked, setAsked] = useState(false)
  const camps = useQuery({ queryKey: ['campaigns', 'pick'], queryFn: () => listCampaigns({ limit: 200, offset: 0 }), staleTime: 30_000 })
  const pm = useQuery({ queryKey: ['part-map', map], queryFn: () => getPartMap(map), enabled: !!map, retry: false })
  const ready = !!b && !!map && pm.isSuccess
  const q = useQuery({
    queryKey: ['campaign-compare', c.campaign_id, b, map, metric, match, tol],
    queryFn: () => compareCampaigns({ a: c.campaign_id, b, part_map: map, metric: metric || 'peak_stress', match: match || 'doe', tol_deg: Number(tol) || 5 }),
    enabled: asked && ready, retry: false,
  })
  const d = q.data
  return (
    <Section title="리비전 비교 — 이 캠페인(앞) → 다른 캠페인(뒤)">
      <p className="text-xs text-muted">두 리비전을 파트 짝 표로 이어 공통 각도에서 지표 하나를 견줍니다(짝마다 뒤 / 앞 비의 가운데값 · 상위 5 합). 근거가 name 뿐인 짝은 쓰지 않습니다.</p>
      <div className="flex flex-wrap items-end gap-3">
        <FormField label="뒤 리비전 캠페인" className="w-64">
          <Select value={b} onChange={(e) => { setB(e.target.value || null); setAsked(false) }}>
            <option value="">고르기…</option>
            {(camps.data?.campaigns ?? []).filter((x) => x.campaign_id !== c.campaign_id).map((x) => <option key={x.campaign_id} value={x.campaign_id}>{x.name}{x.dev_rev ? ` · ${x.dev_rev}` : ''}</option>)}
          </Select>
        </FormField>
        <FormField label="지표" className="w-48">
          <Select value={metric || 'peak_stress'} onChange={(e) => { setMetric(e.target.value === 'peak_stress' ? null : e.target.value); setAsked(false) }}>
            {METRICS.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
          </Select>
        </FormField>
        <FormField label="각도 맞춤" className="w-44">
          <Select value={match || 'doe'} onChange={(e) => { setMatch(e.target.value === 'doe' ? null : e.target.value); setAsked(false) }}>
            <option value="doe">같은 DOE</option><option value="angle">각거리 허용치 안</option>
          </Select>
        </FormField>
        {match === 'angle' && <FormField label="허용치(도)" className="w-24"><Input type="number" min={0.1} max={90} step="any" value={tol} onChange={(e) => { setTol(e.target.value); setAsked(false) }} /></FormField>}
      </div>
      <PartMapBox mapId={map} onMap={(id) => { setMap(id); setAsked(false) }} fromModel={c.name} toModel={camps.data?.campaigns.find((x) => x.campaign_id === b)?.name ?? ''} />
      {pm.isError && <QueryError error={pm.error} what="파트 짝 표를 열지 못했습니다" />}
      <Button variant="primary" disabled={!ready || q.isFetching} onClick={() => { setAsked(true); if (asked) void q.refetch() }}>
        {q.isFetching ? <Spinner /> : <GitCompare size={15} aria-hidden />} 비교
      </Button>
      {!b && <div className="text-xs text-muted">뒤 리비전 캠페인과 파트 짝 표를 고르면 비교합니다.</div>}
      {asked && q.isError && <QueryError error={q.error} onRetry={() => q.refetch()} what="비교하지 못했습니다" />}
      {asked && d && (
        <div className="space-y-3 border-t border-border pt-3">
          <div className="text-xs flex flex-wrap gap-x-4" role="status">
            <span className="font-medium">공통 각도 {d.header.common_angles}</span><span>짝 {d.header.pairs_compared}</span>
            <span>크기 상 {d.header.size_counts.high} · 중 {d.header.size_counts.mid} · 하 {d.header.size_counts.low}</span>
            <span>name 뿐인 짝(뺌) {d.header.name_only_skipped}</span><span>값을 못 맞춘 짝 {d.header.unmatched_pairs}</span>
          </div>
          <div className="grid gap-2 md:grid-cols-2 text-xs">
            <div><span className="text-muted">앞 </span><HeaderLine h={d.header.a.header} /></div>
            <div><span className="text-muted">뒤 </span><HeaderLine h={d.header.b.header} /></div>
          </div>
          {!d.pairs.length ? <EmptyState title="견준 짝이 없습니다" hint="공통 각도가 없거나 짝의 값이 비었습니다." /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs" aria-label="리비전 비교">
                <thead className="text-muted"><tr className="text-left border-b border-border">
                  <th className="py-1 pr-2">앞 파트</th><th className="px-2">뒤 파트</th><th className="px-2">근거</th><th className="px-2">역할</th><th className="px-2 text-right">각도</th>
                  <th className="px-2 text-right">비 가운데(뒤/앞)</th><th className="px-2 text-right">상위 5 합 앞</th><th className="px-2 text-right">뒤</th><th className="px-2 text-right">비</th><th className="px-2">크기</th>
                </tr></thead>
                <tbody>
                  {d.pairs.map((p, i) => (
                    <tr key={i} className="border-t border-border/60">
                      <td className="py-1 pr-2">{p.a_pid}</td><td className="px-2">{p.b_pid}</td><td className="px-2">{p.basis}</td><td className="px-2">{p.role ?? '—'}</td>
                      <td className="px-2 text-right">{p.n}</td><td className="px-2 text-right tabular-nums">{num(p.median_ratio, 3)}</td>
                      <td className="px-2 text-right tabular-nums">{num(p.top5_sum_a)}</td><td className="px-2 text-right tabular-nums">{num(p.top5_sum_b)}</td>
                      <td className="px-2 text-right tabular-nums">{num(p.top5_ratio, 3)}</td>
                      <td className="px-2">{p.size ? <Badge tone={p.size === 'high' ? 'failed' : p.size === 'mid' ? 'canceled' : 'default'} title={p.size}>{SIZE_LABEL[p.size]}</Badge> : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="text-xs grid gap-1">
            <div><span className="text-muted">사라진 파트(앞에만) </span>{d.disappeared_parts.join(', ') || '—'}</div>
            <div><span className="text-muted">새로 생긴 파트(뒤에만) </span>{d.new_parts.join(', ') || '—'}</div>
          </div>
        </div>
      )}
    </Section>
  )
}

function PartMapBox({ mapId, onMap, fromModel, toModel }: { mapId: string; onMap: (id: string | null) => void; fromModel: string; toModel: string }) {
  const fileRef = useRef<HTMLInputElement>(null)
  const [open, setOpen] = useState(!mapId)
  const [text, setText] = useState('')
  const [names, setNames] = useState({ from: '', to: '', label: '' })
  const [typed, setTyped] = useState(mapId)
  const parsed = text.trim() ? parsePartMap(text) : null
  const up = useMutation({
    mutationFn: () => importPartMap({
      from_model: (names.from || String(parsed?.extra?.from_model ?? '') || fromModel).trim(),
      to_model: (names.to || String(parsed?.extra?.to_model ?? '') || toModel).trim(),
      label: names.label.trim() || (typeof parsed?.extra?.label === 'string' ? parsed.extra.label : undefined),
      rows: parsed!.rows,
    }),
    onSuccess: (m) => { onMap(m.map_id); setTyped(m.map_id); setOpen(false); setText('') },
  })
  const pm = useQuery({ queryKey: ['part-map', mapId], queryFn: () => getPartMap(mapId), enabled: !!mapId, retry: false })
  return (
    <div className="rounded border border-border p-3 space-y-2 text-xs">
      <div className="flex flex-wrap items-end gap-2">
        <FormField label="파트 짝 표 id(map_id)" className="w-72">
          <Input value={typed} onChange={(e) => setTyped(e.target.value.trim())} placeholder="올린 짝 표의 id" />
        </FormField>
        <Button size="sm" variant="outline" disabled={!typed || typed === mapId} onClick={() => onMap(typed)}>열기</Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen((v) => !v)} aria-expanded={open}><Upload size={13} aria-hidden /> 새 짝 표</Button>
      </div>
      {pm.data && (
        <div role="status" className="text-muted">
          짝 표 <span className="mono text-fg">{pm.data.map_id}</span> — {pm.data.from_model} → {pm.data.to_model}{pm.data.label ? ` · ${pm.data.label}` : ''} · 행 {pm.data.n_rows}
        </div>
      )}
      {open && (
        <div className="space-y-2 border-t border-border pt-2">
          <div className="text-muted">CSV 머리 a_pid · b_pid · basis(짝 근거 — 필수) · center_dist_mm · size_rel_diff · title_token_jaccard · role, 또는 JSON(행 배열 · {'{rows, from_model, to_model, label}'}). 올릴 때마다 새 표가 생깁니다(덮어쓰지 않습니다).</div>
          <div className="flex flex-wrap gap-2">
            <FormField label="앞 모델 이름" className="w-48"><Input value={names.from} onChange={(e) => setNames((o) => ({ ...o, from: e.target.value }))} placeholder={fromModel} /></FormField>
            <FormField label="뒤 모델 이름" className="w-48"><Input value={names.to} onChange={(e) => setNames((o) => ({ ...o, to: e.target.value }))} placeholder={toModel || '뒤 리비전'} /></FormField>
            <FormField label="이름표(선택)" className="w-48"><Input value={names.label} onChange={(e) => setNames((o) => ({ ...o, label: e.target.value }))} /></FormField>
          </div>
          <div className="flex items-center gap-2">
            <input ref={fileRef} type="file" accept=".csv,.json" hidden aria-label="짝 표 파일" onChange={async (e) => { const f = e.target.files?.[0]; if (f) setText(await f.text()); e.target.value = '' }} />
            <Button size="sm" variant="outline" onClick={() => fileRef.current?.click()}><FileUp size={13} aria-hidden /> 파일 고르기</Button>
          </div>
          <FormField label="짝 표 내용(CSV 또는 JSON)"><Textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} placeholder={'a_pid,b_pid,basis,center_dist_mm\n101,201,geometry,0.4'} spellCheck={false} /></FormField>
          {parsed && (parsed.errors.length
            ? <ul role="alert" className="list-disc pl-4 text-danger">{parsed.errors.slice(0, 20).map((e, i) => <li key={i}>{e}</li>)}</ul>
            : <div role="status">행 {parsed.rows.length}개({parsed.format.toUpperCase()})</div>)}
          <Button size="sm" variant="primary" disabled={!parsed || !!parsed.errors.length || up.isPending || !(names.from || fromModel) || !(names.to || toModel || parsed?.extra?.to_model)}
                  onClick={() => up.mutate()}>{up.isPending ? <Spinner /> : <Upload size={13} aria-hidden />} 짝 표 올리기</Button>
          {up.isError && <QueryError error={up.error} what="짝 표를 올리지 못했습니다" />}
        </div>
      )}
    </div>
  )
}

function ConfigPairsView({ campaign: c }: { campaign: Campaign }) {
  const [oldG, setOld] = useParam('old')
  const [newG, setNew] = useParam('new')
  const gens = useQuery({ queryKey: ['campaign-health', c.campaign_id, 'generations'], queryFn: () => provenance(c.campaign_id, { limit: 1, offset: 0 }) })
  const st = useQuery({ queryKey: ['campaign-settings', c.campaign_id], queryFn: () => getSettings(c.campaign_id) })
  const names = (gens.data?.generations ?? []).map((g) => g.config_generation).filter((g): g is string => !!g)
  const rule = st.data?.pair_rule
  const q = useQuery({
    queryKey: ['campaign-analysis', c.campaign_id, 'config-pairs', oldG, newG],
    queryFn: () => configPairs(c.campaign_id, { old: oldG, new: newG }),
    enabled: !!oldG && !!newG && !!rule, retry: false,
  })
  const d = q.data
  return (
    <Section title="설정 쌍 비교 — 같은 DOE 를 옛 · 새 설정 세대로" right={
      <Link to={`/campaigns/${c.campaign_id}?tab=settings`} className="text-xs text-primary hover:underline">쌍 규칙은 설정 탭에서 →</Link>
    }>
      {st.isSuccess && !rule && <div role="alert" className="text-xs text-warning">쌍 규칙이 없습니다 — 설정 탭의 「설정 쌍 규칙」 을 먼저 둡니다.</div>}
      {st.isError && <QueryError error={st.error} onRetry={() => st.refetch()} what="쌍 규칙(설정)을 불러오지 못했습니다 — 견줄 수 없습니다" />}
      {rule && <div className="text-xs text-muted">규칙 — {rule.metrics.map((m) => `${m.metric}${m.group_key ? `(${m.group_key})` : ''} ≤ ${m.max_diff_pct} %`).join(' · ')} · 순위 상관 ≥ {rule.rank_corr_min} · 넘은 쌍 ≤ {rule.max_failed_pairs}</div>}
      <div className="flex flex-wrap items-end gap-3">
        <FormField label="옛 세대" className="w-44">
          <Select value={oldG} onChange={(e) => setOld(e.target.value || null)}><option value="">고르기…</option>{names.map((g) => <option key={g} value={g}>{g}</option>)}</Select>
        </FormField>
        <FormField label="새 세대" className="w-44">
          <Select value={newG} onChange={(e) => setNew(e.target.value || null)}><option value="">고르기…</option>{names.map((g) => <option key={g} value={g}>{g}</option>)}</Select>
        </FormField>
        {names.length < 2 && <span className="text-xs text-muted pb-2">이름표가 붙은 설정 세대가 둘 이상이어야 합니다(지금 {names.length}).</span>}
      </div>
      {q.isFetching ? <Spinner /> : q.isError ? <QueryError error={q.error} onRetry={() => q.refetch()} what="설정 쌍을 견주지 못했습니다" /> : d && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2 text-xs" role="status">
            <Badge tone={PAIRS_VERDICT_TONE[d.verdict]} title={d.verdict}>{label(PAIRS_VERDICT_LABEL, d.verdict)}</Badge>
            <span>공통 DOE {d.common_doe} · 넘은 쌍 {d.failed_pairs}/{d.max_failed_pairs}</span>
            {d.only_old.length > 0 && <span className="text-muted">옛 세대만 {d.only_old.length}</span>}
            {d.only_new.length > 0 && <span className="text-muted">새 세대만 {d.only_new.length}</span>}
          </div>
          <div className="text-xs">{d.rank_correlation.map((r, i) => (
            <span key={i} className={r.below_min ? 'text-danger mr-3' : 'mr-3'}>{r.metric}({r.group_key}) 순위 상관 {num(r.rank_corr, 3)} · n {r.n}</span>
          ))}</div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs" aria-label="설정 쌍">
              <thead className="text-muted"><tr className="text-left border-b border-border">
                <th className="py-1 pr-2">DOE</th><th className="px-2">무리</th><th className="px-2">지표</th><th className="px-2 text-right">옛</th><th className="px-2 text-right">새</th>
                <th className="px-2 text-right">차 %</th><th className="px-2 text-right">허용 %</th>
              </tr></thead>
              <tbody>{d.pairs.map((p, i) => (
                <tr key={i} className={p.over ? 'border-t border-border/60 text-danger' : 'border-t border-border/60'}>
                  <td className="py-1 pr-2">{p.doe}</td><td className="px-2">{p.group_key}</td><td className="px-2">{p.metric}</td>
                  <td className="px-2 text-right tabular-nums">{num(p.old)}</td><td className="px-2 text-right tabular-nums">{num(p.new)}</td>
                  <td className="px-2 text-right tabular-nums">{num(p.diff_pct, 3)}</td><td className="px-2 text-right">{p.max_diff_pct}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </div>
      )}
    </Section>
  )
}
