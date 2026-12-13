// 캠페인 설명 칸 폼 — 만들기와 고치기가 함께 쓴다(이름 · 과제 · 개발 단계 · 해석 방법 · 대상 · DOE 전략 · 낙하 높이 · 지속 시간 · 두께 축 · 충격자). 칸 검사는 API 와 같다
import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { FormField, Input, Select } from '@/shared/ui/ui'
import type { Campaign, CampaignFields } from './api'

type Text = Record<'name' | 'project' | 'dev_rev' | 'analysis_method' | 'analysis_target' | 'doe_strategy' | 'drop_height_mm' | 'duration_ms'
  | 'thickness_axis' | 'mass_g' | 'height_mm' | 'ke_mj', string>

const s = (v: unknown) => (v == null ? '' : String(v))

export function initialText(c?: Campaign | null): Text {
  return {
    name: s(c?.name), project: s(c?.project), dev_rev: s(c?.dev_rev), analysis_method: s(c?.analysis_method),
    analysis_target: s(c?.analysis_target), doe_strategy: s(c?.doe_strategy), drop_height_mm: s(c?.drop_height_mm),
    duration_ms: s(c?.duration_ms), thickness_axis: s(c?.thickness_axis), mass_g: s(c?.impactor?.mass_g),
    height_mm: s(c?.impactor?.height_mm), ke_mj: s(c?.impactor?.ke_mj),
  }
}

const LIMITS: Array<[keyof Text, string, number]> = [
  ['name', '이름', 255], ['project', '과제', 64], ['dev_rev', '개발 단계', 8], ['analysis_method', '해석 방법', 64],
  ['analysis_target', '해석 대상', 64], ['doe_strategy', 'DOE 전략', 64],
]
const NUMS: Array<[keyof Text, string]> = [['drop_height_mm', '낙하 높이'], ['duration_ms', '지속 시간'], ['mass_g', '충격자 질량'],
  ['height_mm', '충격자 높이'], ['ke_mj', '충격자 KE']]

/** 칸 글 → API 몸 + 검사 글. 고치기(initial 이 있으면)는 바뀐 칸만, 비운 칸은 null */
export function buildFields(t: Text, initial?: Text): { body: CampaignFields; errors: string[] } {
  const errors: string[] = []
  if (!t.name.trim()) errors.push('이름을 넣으십시오')
  for (const [k, l, max] of LIMITS) if (t[k].trim().length > max) errors.push(`${l}: ${max}자 이하여야 합니다`)
  const num = (k: keyof Text, l: string): number | null => {
    const v = t[k].trim()
    if (!v) return null
    const n = Number(v)
    if (!Number.isFinite(n) || n < 0) { errors.push(`${l}: 0 이상의 수여야 합니다`); return null }
    return n
  }
  const nums = Object.fromEntries(NUMS.map(([k, l]) => [k, num(k, l)])) as Record<string, number | null>
  const str = (k: keyof Text) => t[k].trim() || null
  const imp = { mass_g: nums.mass_g, height_mm: nums.height_mm, ke_mj: nums.ke_mj }
  const hasImp = Object.values(imp).some((v) => v != null)
  const full: CampaignFields = {
    name: t.name.trim(), project: str('project'), dev_rev: str('dev_rev'), analysis_method: str('analysis_method'),
    analysis_target: str('analysis_target'), doe_strategy: str('doe_strategy'), drop_height_mm: nums.drop_height_mm,
    duration_ms: nums.duration_ms, thickness_axis: (str('thickness_axis') as CampaignFields['thickness_axis']) ?? null,
    impactor: hasImp ? Object.fromEntries(Object.entries(imp).filter(([, v]) => v != null)) : null,
  }
  if (!initial) {
    // 만들기 — 빈 칸은 보내지 않는다
    return { body: Object.fromEntries(Object.entries(full).filter(([, v]) => v != null)) as CampaignFields, errors }
  }
  const before = buildFields(initial).body as Record<string, unknown>
  const body: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(full)) {
    if (JSON.stringify(v ?? null) !== JSON.stringify(before[k] ?? null)) body[k] = v
  }
  return { body: body as CampaignFields, errors }
}

export function CampaignFieldsForm({ id, initial, onSubmit, children }: {
  id: string
  initial?: Campaign | null
  onSubmit: (built: { body: CampaignFields; errors: string[] }) => void
  /** 폼 끝(단추 · 오류) */
  children?: ReactNode
}) {
  const [t, setT] = useState<Text>(() => initialText(initial))
  const set = (k: keyof Text) => (e: { target: { value: string } }) => setT((o) => ({ ...o, [k]: e.target.value }))
  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit(buildFields(t, initial ? initialText(initial) : undefined))
  }
  return (
    <form id={id} onSubmit={submit} className="space-y-3" noValidate>
      <FormField label="이름 *" hint="내 캠페인 안에서 하나뿐이어야 합니다">
        <Input value={t.name} onChange={set('name')} maxLength={255} required autoFocus={!initial} />
      </FormField>
      <div className="grid gap-3 sm:grid-cols-2">
        <FormField label="과제" hint="적어 두는 값 — 리포트 메타는 반입 칸이 정합니다"><Input value={t.project} onChange={set('project')} maxLength={64} /></FormField>
        <FormField label="개발 단계" hint="pre · dv1 … dvr · pv … · pra · mp"><Input value={t.dev_rev} onChange={set('dev_rev')} maxLength={8} placeholder="dv1" /></FormField>
        <FormField label="해석 방법"><Input value={t.analysis_method} onChange={set('analysis_method')} maxLength={64} /></FormField>
        <FormField label="해석 대상"><Input value={t.analysis_target} onChange={set('analysis_target')} maxLength={64} /></FormField>
        <FormField label="DOE 전략"><Input value={t.doe_strategy} onChange={set('doe_strategy')} maxLength={64} placeholder="fullangle_26" /></FormField>
        <FormField label="두께 축" hint="분석이 두께축을 안 받으면 이 값(없으면 Z)">
          <Select value={t.thickness_axis} onChange={set('thickness_axis')}>
            <option value="">정하지 않음</option><option value="X">X</option><option value="Y">Y</option><option value="Z">Z</option>
          </Select>
        </FormField>
        <FormField label="낙하 높이(mm)"><Input type="number" min={0} step="any" value={t.drop_height_mm} onChange={set('drop_height_mm')} /></FormField>
        <FormField label="지속 시간(ms)"><Input type="number" min={0} step="any" value={t.duration_ms} onChange={set('duration_ms')} /></FormField>
      </div>
      <fieldset className="rounded border border-border p-2">
        <legend className="px-1 text-xs text-muted">충격자(아는 것만)</legend>
        <div className="grid gap-3 sm:grid-cols-3">
          <FormField label="질량(g)"><Input type="number" min={0} step="any" value={t.mass_g} onChange={set('mass_g')} /></FormField>
          <FormField label="높이(mm)"><Input type="number" min={0} step="any" value={t.height_mm} onChange={set('height_mm')} /></FormField>
          <FormField label="운동 에너지(mJ)"><Input type="number" min={0} step="any" value={t.ke_mj} onChange={set('ke_mj')} /></FormField>
        </div>
      </fieldset>
      {children}
    </form>
  )
}
