// 캠페인 설정 탭 — 일곱 구역(건강 문턱 · 필수 추출 · 부품 무리 · 기준값 · 부분충격 자리 · 설정 쌍 규칙 · 틀 이동값)을 한 폼에서 고쳐 한 번에 저장(PATCH …/settings — 모두 검사한 뒤 한 커밋, 바뀐 구역만 보낸다 · 틀리면 그 구역에 말한다)
import { useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { FileUp, Plus, Save, Trash2, Undo2 } from 'lucide-react'
import { Badge, Button, Card, CardBody, FormField, Input, Select, Spinner, Textarea } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'
import { cn } from '@/shared/lib/cn'
import {
  getSettings, MARGIN_AXES, METRICS, patchSettings, SETTING_SECTIONS, THRESHOLD_INFO, THRESHOLD_KEYS,
  type Campaign, type CampaignSettings, type SettingSection,
} from './api'
import { SECTION_LABEL } from './labels'
import { useCampaignRefresh } from './parts'
import { emptyCriterion, fromSettings, planPatch, sectionsOfError, type SettingsForm } from './settingsForm'

export function SettingsTab({ campaign: c }: { campaign: Campaign }) {
  const st = useQuery({ queryKey: ['campaign-settings', c.campaign_id], queryFn: () => getSettings(c.campaign_id) })
  // 저장한 구역 — 폼이 새 값에서 다시 시작해도(아래 key) 알림은 남는다
  const [saved, setSaved] = useState<SettingSection[] | null>(null)
  // 폼의 키는 저장이 성공했을 때만 올린다 — 예전엔 받은 때(dataUpdatedAt)라, 다시 연결 · 다른 탭의 새로 고침으로 다시 받기만 해도 폼이 새로
  // 시작해 고치던 값을 버렸다(검토 12-04). 그 밖에 새 값이 오면 폼이 묻는다(Form 의 drifted)
  const [formKey, setFormKey] = useState(0)
  if (st.isLoading) return <Spinner />
  if (!st.data) return <QueryError error={st.error} onRetry={() => st.refetch()} what="설정을 불러오지 못했습니다" />
  return (
    <div className="space-y-2">
      {/* 다시 받기가 실패해도 고치던 폼은 그대로 둔다 */}
      {st.isError && <QueryError error={st.error} onRetry={() => st.refetch()} what="설정을 다시 받지 못했습니다(고치던 폼은 그대로입니다)" />}
      <Form key={formKey} campaign={c} latest={st.data} saved={saved} setSaved={setSaved}
            onSaved={async () => { await st.refetch(); setFormKey((k) => k + 1) }} />
    </div>
  )
}

// latest — 지금 받아 둔 설정(다시 받으면 바뀐다). 폼은 마운트 때의 값(base)에서 시작한다
function Form({ campaign: c, latest, saved, setSaved, onSaved }: {
  campaign: Campaign; latest: CampaignSettings; saved: SettingSection[] | null
  setSaved: (v: SettingSection[] | null) => void; onSaved: () => Promise<void>
}) {
  const refresh = useCampaignRefresh(c.campaign_id)
  // 폼이 시작한 값 — 바뀐 구역은 이것과 견준다. 그 뒤 새로 받은 값(latest)과 섞지 않는다(안 고친 구역에 옛 값을 실어 남의 새 값을 덮지 않게)
  const [base, setBase] = useState<CampaignSettings>(latest)
  const [f, setF] = useState<SettingsForm>(() => fromSettings(latest))
  const [tried, setTried] = useState(false)
  const plan = useMemo(() => planPatch(f, base), [f, base])
  const save = useMutation({
    mutationFn: () => patchSettings(c.campaign_id, plan.body),
    onSuccess: async (r) => { setSaved(r.changed); refresh(); await onSaved() },
  })
  // 고치는 동안 서버의 설정이 바뀌었다(다른 탭 · 다른 사람 · 건강 탭의 구역 저장) — 고친 것이 없으면 새 값으로 다시 시작하고, 있으면 버리지
  // 않고 묻는다(사용자 결정 「버리지 않는다」 — 검토 12-04, 이 쿼리의 다시 연결 새로 받기는 그대로 둔다)
  // 저장이 성공해 새로 받는 동안(곧 새 키로 다시 시작한다)은 묻지 않는다 — 내 저장이 낸 새 값이다
  const drifted = !save.isPending && !save.isSuccess && latest !== base && JSON.stringify(latest) !== JSON.stringify(base)
  const restart = (to: CampaignSettings) => { setBase(to); setF(fromSettings(to)); setTried(false); save.reset() }
  useEffect(() => {
    if (drifted && !plan.dirty.length) restart(latest)
  }, [drifted, latest]) // eslint-disable-line react-hooks/exhaustive-deps
  const serverBy = save.isError ? sectionsOfError(save.error) : {}
  const blocked = Object.keys(plan.errors).length > 0
  const up = <K extends keyof SettingsForm>(k: K, v: SettingsForm[K]) => { setF((o) => ({ ...o, [k]: v })); setSaved(null) }
  const submit = () => {
    setTried(true)
    if (blocked || !plan.dirty.length) return
    save.mutate()
  }
  const sec = (k: SettingSection, body: ReactNode, hint?: string) => (
    <fieldset className={cn('rounded-lg border bg-surface', (tried && plan.errors[k]) || serverBy[k] ? 'border-danger/60' : 'border-border')} aria-describedby={`set-${k}-err`}>
      <legend className="mx-3 px-1 text-sm font-medium flex items-center gap-2">
        {SECTION_LABEL[k]}
        {plan.dirty.includes(k) && <Badge tone="running">바뀜</Badge>}
        {plan.errors[k] && <Badge tone="failed">고칠 것</Badge>}
      </legend>
      <div className="px-3 pb-3 space-y-2 text-sm">
        {hint && <p className="text-xs text-muted">{hint}</p>}
        {body}
        <div id={`set-${k}-err`}>
          {tried && plan.errors[k] && <ul role="alert" className="list-disc pl-5 text-xs text-danger">{plan.errors[k]!.map((e, i) => <li key={i}>{e}</li>)}</ul>}
          {serverBy[k] && <ul role="alert" className="list-disc pl-5 text-xs text-danger">{serverBy[k].map((e, i) => <li key={i}>서버 — {e}</li>)}</ul>}
        </div>
      </div>
    </fieldset>
  )

  const bar = (
    <Card className="sticky top-0 z-10">
      <CardBody className="flex flex-wrap items-center gap-2 py-2">
        <span className="text-sm">
          {plan.dirty.length ? <>바뀐 구역 — {plan.dirty.map((k) => SECTION_LABEL[k]).join(' · ')}</> : <span className="text-muted">바뀐 구역이 없습니다</span>}
          {blocked && <span className="text-danger"> · 고칠 것 — {Object.keys(plan.errors).map((k) => SECTION_LABEL[k as SettingSection]).join(' · ')}</span>}
        </span>
        <span className="flex-1" />
        <Button variant="ghost" disabled={save.isPending} onClick={() => { setF(fromSettings(base)); setTried(false); save.reset() }}><Undo2 size={14} aria-hidden /> 되돌리기</Button>
        <Button variant="primary" disabled={save.isPending || !plan.dirty.length && !blocked} onClick={submit}>
          {save.isPending ? <Spinner /> : <Save size={14} aria-hidden />} 설정 저장(한 번에)
        </Button>
      </CardBody>
      {drifted && plan.dirty.length > 0 && (
        <div role="alert" className="px-4 pb-2 text-xs text-warning flex flex-wrap items-center gap-2">
          <span>고치는 동안 서버의 설정이 바뀌었습니다(다른 탭 · 다른 사람). 고친 것은 그대로 두었습니다 — 저장하면 고친 구역만 내 값으로 덮고 다른 구역의
            새 값은 건드리지 않습니다.</span>
          <Button size="sm" variant="outline" onClick={() => restart(latest)}>새 값 불러오기(고친 것 버림)</Button>
        </div>
      )}
      {(saved || save.isError || (tried && blocked)) && (
        <div className="px-4 pb-2 text-xs">
          {saved && <div role="status" className="text-success">설정 {saved.length}개 구역을 한 번에 바꿨습니다 — {saved.map((k) => SECTION_LABEL[k]).join(' · ')}</div>}
          {tried && blocked && <div role="alert" className="text-danger">고칠 것이 있어 보내지 않았습니다 — 빨간 구역을 보십시오. 아무것도 바뀌지 않았습니다.</div>}
          {save.isError && <QueryError error={save.error} what={`설정을 저장하지 못했습니다 — ${Object.keys(serverBy).filter(Boolean).map((k) => SECTION_LABEL[k as SettingSection]).join(' · ') || '구역 모름'}(아무것도 바뀌지 않았습니다)`} />}
        </div>
      )}
    </Card>
  )

  return (
    <div className="space-y-4">
      <p className="text-xs text-muted">
        고친 구역을 모두 검사한 뒤 한 커밋으로 씁니다 — 하나라도 틀리거나 쓰다 실패하면 아무것도 바뀌지 않습니다. 바뀌지 않은 구역은 보내지 않습니다.
        목록 구역은 비우고 저장하면 지웁니다. 쌍 규칙 · 이동값은 지우는 길이 없습니다(바꾸기만).
      </p>
      {bar}
      {sec('health_thresholds', (
        <div className="grid gap-3 sm:grid-cols-3">
          {THRESHOLD_KEYS.map((k) => (
            <FormField key={k} label={THRESHOLD_INFO[k].label} hint={`기본 ${base.health_thresholds.defaults[k]}`}>
              <Input type="number" step="any" value={f.thresholds[k]} placeholder={`기본 ${base.health_thresholds.defaults[k]}`}
                     onChange={(e) => up('thresholds', { ...f.thresholds, [k]: e.target.value })} />
            </FormField>
          ))}
        </div>
      ), '빈 칸은 기본값입니다.')}

      {sec('required_extractions', (
        <Rows
          rows={f.required} onChange={(v) => up('required', v)} add={() => ({ field: '', parts: '', states: 'all' as const })} addLabel="필수 추출 항목"
          render={(r, set, i) => (
            <>
              <FormField label={`장 ${i + 1}`} className="w-40"><Input value={r.field} onChange={(e) => set({ field: e.target.value })} placeholder="예 stress" /></FormField>
              <FormField label="파트(비우면 모두)" className="w-40"><Input value={r.parts} onChange={(e) => set({ parts: e.target.value })} placeholder="예 12, 15" /></FormField>
              <FormField label="상태" className="w-32">
                <Select value={r.states} onChange={(e) => set({ states: e.target.value as 'all' | 'sampled' })}><option value="all">모든 상태</option><option value="sampled">표본 상태</option></Select>
              </FormField>
            </>
          )} />
      ), '없으면 모든 런의 d3plot 삭제가 보류됩니다.')}

      {sec('part_groups', (
        <Rows
          rows={f.groups} onChange={(v) => up('groups', v)} add={() => ({ group_key: '', label: '', part_ids: '', part_key: '' })} addLabel="무리"
          render={(g, set, i) => (
            <>
              <FormField label={`무리 키 ${i + 1}`} className="w-32"><Input value={g.group_key} onChange={(e) => set({ group_key: e.target.value })} placeholder="예 front" /></FormField>
              <FormField label="이름" className="w-36"><Input value={g.label} onChange={(e) => set({ label: e.target.value })} placeholder="예 앞 유리" /></FormField>
              <FormField label="파트 id(쉼표로)" className="w-48"><Input value={g.part_ids} onChange={(e) => set({ part_ids: e.target.value })} placeholder="예 12, 15" /></FormField>
              <FormField label="부품 열쇠(선택)" className="w-32"><Input value={g.part_key} onChange={(e) => set({ part_key: e.target.value })} /></FormField>
            </>
          )} />
      ), '각도 표 · 통계 · 지도 · 여유는 무리마다 셉니다. 비우면 모든 파트를 무리 하나(all)로 셉니다. all 은 늘 모든 파트라 무리 키로 쓸 수 없습니다.')}

      {sec('criteria', (
        <Rows
          rows={f.criteria} onChange={(v) => up('criteria', v)} add={emptyCriterion} addLabel="기준값"
          render={(r, set, i) => {
            const axis = MARGIN_AXES.find((a) => a.key === r.metric_axis)
            return (
              <>
                <FormField label={`대상 ${i + 1}`} className="w-28">
                  <Select value={r.target} onChange={(e) => set({ target: e.target.value as 'group' | 'part', key: e.target.value === 'group' ? 'all' : '' })}>
                    <option value="group">무리</option><option value="part">파트</option>
                  </Select>
                </FormField>
                <FormField label={r.target === 'group' ? '무리 키' : '파트 id'} className="w-28">
                  {r.target === 'group' ? (
                    <Input list="campaign-group-keys" value={r.key} onChange={(e) => set({ key: e.target.value })} />
                  ) : <Input type="number" min={1} value={r.key} onChange={(e) => set({ key: e.target.value })} />}
                </FormField>
                <FormField label="지표 축" className="w-44">
                  <Select value={r.metric_axis} onChange={(e) => set({ metric_axis: e.target.value })}>
                    {MARGIN_AXES.map((a) => <option key={a.key} value={a.key}>{a.label}</option>)}
                  </Select>
                </FormField>
                <FormField label={`기준값${axis?.unit ? `(${axis.unit})` : ''}`} className="w-28"><Input type="number" step="any" min={0} value={r.criterion_value} onChange={(e) => set({ criterion_value: e.target.value })} /></FormField>
                <FormField label="고장모드" className="w-28"><Input value={r.failure_mode} onChange={(e) => set({ failure_mode: e.target.value })} /></FormField>
                <FormField label="출처 플랫폼" className="w-28"><Input value={r.source_platform} onChange={(e) => set({ source_platform: e.target.value })} /></FormField>
                <FormField label="출처 레코드" className="w-28"><Input value={r.source_record_id} onChange={(e) => set({ source_record_id: e.target.value })} /></FormField>
                <FormField label="판" className="w-20"><Input value={r.version} onChange={(e) => set({ version: e.target.value })} /></FormField>
              </>
            )
          }} />
      ), '부품 여유 · 자리 비 · 자동 파이프라인 판정이 이 기준값만 씁니다(리포트의 항복값은 쓰지 않습니다). 단위는 지표 축이 정합니다. 무리 all 은 늘 모든 파트입니다.')}
      <datalist id="campaign-group-keys">
        <option value="all">모든 파트</option>{f.groups.map((g) => g.group_key && <option key={g.group_key} value={g.group_key} />)}
      </datalist>

      {sec('sites', <SitesBox text={f.sitesText} onChange={(v) => up('sitesText', v)} />,
        '부분충격 캠페인의 자리 표입니다 — JSON 배열(자리 지표 metrics 까지) 또는 CSV(site_id · face · col · row · x_mm · y_mm · under_category · run_key · impactor.* · footprint.measured). 비우면 지웁니다.')}

      {sec('pair_rule', (
        <div className="space-y-2">
          <Rows
            rows={f.pair.metrics} onChange={(v) => up('pair', { ...f.pair, metrics: v })} add={() => ({ metric: 'peak_stress', group_key: '', max_diff_pct: '' })} addLabel="지표"
            render={(m, set, i) => (
              <>
                <FormField label={`지표 ${i + 1}`} className="w-48">
                  <Select value={m.metric} onChange={(e) => set({ metric: e.target.value })}>{METRICS.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</Select>
                </FormField>
                <FormField label="무리(비우면 all = 모든 파트)" className="w-48"><Input list="campaign-group-keys" value={m.group_key} onChange={(e) => set({ group_key: e.target.value })} /></FormField>
                <FormField label="최대 차(%)" className="w-28"><Input type="number" step="any" min={0} value={m.max_diff_pct} onChange={(e) => set({ max_diff_pct: e.target.value })} /></FormField>
              </>
            )} />
          <div className="flex flex-wrap gap-3">
            <FormField label="순위 상관 하한" hint="−1 ~ 1 · 기본 0.9" className="w-40"><Input type="number" step="any" value={f.pair.rank_corr_min} placeholder="기본 0.9" onChange={(e) => up('pair', { ...f.pair, rank_corr_min: e.target.value })} /></FormField>
            <FormField label="넘은 쌍 상한" hint="넘으면 전량 재실행 · 기본 2" className="w-40"><Input type="number" min={0} step={1} value={f.pair.max_failed_pairs} placeholder="기본 2" onChange={(e) => up('pair', { ...f.pair, max_failed_pairs: e.target.value })} /></FormField>
          </div>
        </div>
      ), '같은 DOE 를 옛 · 새 설정 세대로 돌린 쌍의 합격 규칙(비교 탭의 설정 쌍 비교).')}

      {sec('frame_offset', (
        <div className="flex flex-wrap gap-3">
          {(['dx', 'dy', 'dz'] as const).map((k) => (
            <FormField key={k} label={`${k}(mm)`} className="w-28"><Input type="number" step="any" value={f.offset[k]} onChange={(e) => up('offset', { ...f.offset, [k]: e.target.value })} /></FormField>
          ))}
          <FormField label="근거" className="w-72"><Input value={f.offset.source} onChange={(e) => up('offset', { ...f.offset, source: e.target.value })} placeholder="예 덱 원점 메모" /></FormField>
        </div>
      ), '결과(d3plot) 틀 → 덱 틀 이동값 — 덱 좌표 = 결과 좌표 + (dx, dy, dz). 핫스팟 자리가 씁니다.')}
      <p className="sr-only" aria-live="polite">{SETTING_SECTIONS.filter((k) => plan.dirty.includes(k)).length}개 구역이 바뀌었습니다</p>
    </div>
  )
}

/** 줄 편집 — 줄마다 칸 · 빼기 단추, 끝에 더하기 */
function Rows<T>({ rows, onChange, add, addLabel, render }: {
  rows: T[]; onChange: (v: T[]) => void; add: () => T; addLabel: string
  render: (row: T, set: (patch: Partial<T>) => void, i: number) => ReactNode
}) {
  return (
    <div className="space-y-2">
      {!rows.length && <div className="text-xs text-muted">없음</div>}
      {rows.map((r, i) => (
        <div key={i} className="flex flex-wrap items-end gap-2 border-b border-border/60 pb-2">
          {render(r, (patch) => onChange(rows.map((x, j) => (j === i ? { ...x, ...patch } : x))), i)}
          <Button size="sm" variant="ghost" aria-label={`${addLabel} ${i + 1} 빼기`} onClick={() => onChange(rows.filter((_, j) => j !== i))}><Trash2 size={13} aria-hidden /></Button>
        </div>
      ))}
      <Button size="sm" variant="outline" onClick={() => onChange([...rows, add()])}><Plus size={13} aria-hidden /> {addLabel} 더하기</Button>
    </div>
  )
}

function SitesBox({ text, onChange }: { text: string; onChange: (v: string) => void }) {
  const ref = useRef<HTMLInputElement>(null)
  return (
    <div className="space-y-2">
      <div className="flex gap-2">
        <input ref={ref} type="file" accept=".json,.csv" hidden aria-label="자리 표 파일" onChange={async (e) => { const f = e.target.files?.[0]; if (f) onChange(await f.text()); e.target.value = '' }} />
        <Button size="sm" variant="outline" onClick={() => ref.current?.click()}><FileUp size={13} aria-hidden /> 파일에서 불러오기</Button>
        {text && <Button size="sm" variant="ghost" onClick={() => onChange('')}><Trash2 size={13} aria-hidden /> 비우기</Button>}
      </div>
      <FormField label="자리 표(JSON 또는 CSV)">
        <Textarea rows={6} value={text} onChange={(e) => onChange(e.target.value)} spellCheck={false}
                  placeholder={'[{"site_id": "T01", "face": "TOP", "x_mm": 0, "y_mm": 0, "run_key": "stcx:1:T01"}]'} />
      </FormField>
    </div>
  )
}
