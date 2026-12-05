// 캠페인 설정 폼의 셈 — GET …/settings 를 폼 칸(글)으로, 폼을 PATCH …/settings 몸으로(구역마다 검사 · 바뀐 구역만), 서버 오류를 구역으로 나눈다
import { errorInfo } from '@/shared/api/client'
import {
  MARGIN_AXES, SETTING_SECTIONS, THRESHOLD_INFO, THRESHOLD_KEYS,
  type CampaignSettings, type SettingSection, type SettingsPatch, type ThresholdKey,
} from './api'
import { parseSites } from './parse'

export interface RequiredRow { field: string; parts: string; states: 'all' | 'sampled' }
export interface GroupRow { group_key: string; label: string; part_ids: string; part_key: string }
export interface CriterionRow {
  target: 'group' | 'part'; key: string; failure_mode: string; metric_axis: string; criterion_value: string
  source_platform: string; source_record_id: string; version: string
}
export interface PairMetricRow { metric: string; group_key: string; max_diff_pct: string }
export interface SettingsForm {
  thresholds: Record<ThresholdKey, string>
  required: RequiredRow[]
  groups: GroupRow[]
  criteria: CriterionRow[]
  sitesText: string
  pair: { metrics: PairMetricRow[]; rank_corr_min: string; max_failed_pairs: string }
  offset: { dx: string; dy: string; dz: string; source: string }
}

const s = (v: unknown): string => (v == null ? '' : String(v))
const KEY_RE = /^[^\s\x00-\x1f\x7f]+$/

export function emptyCriterion(): CriterionRow {
  return { target: 'group', key: 'all', failure_mode: '', metric_axis: 'von_mises', criterion_value: '', source_platform: '', source_record_id: '', version: '' }
}

/** 지금 값 → 폼 칸. 문턱은 기본값에서 바꾼 칸만 채운다(빈 칸 = 기본값) */
export function fromSettings(st: CampaignSettings): SettingsForm {
  const thr = Object.fromEntries(THRESHOLD_KEYS.map((k) => [k, st.health_thresholds.changed.includes(k) ? s(st.health_thresholds.values[k]) : ''])) as Record<ThresholdKey, string>
  return {
    thresholds: thr,
    required: (st.required_extractions ?? []).map((r) => ({ field: r.field, parts: (r.parts ?? []).join(', '), states: r.states })),
    groups: st.part_groups.map((g) => ({ group_key: g.group_key, label: s(g.label), part_ids: (g.part_ids ?? []).join(', '), part_key: s(g.part_key) })),
    criteria: st.criteria.map((c) => ({
      target: c.part_id != null ? 'part' : 'group', key: c.part_id != null ? s(c.part_id) : s(c.group_key), failure_mode: s(c.failure_mode),
      metric_axis: c.metric_axis, criterion_value: s(c.criterion_value), source_platform: s(c.source_platform),
      source_record_id: s(c.source_record_id), version: s(c.version),
    })),
    sitesText: st.sites.length ? JSON.stringify(st.sites, null, 1) : '',
    pair: st.pair_rule
      ? { metrics: st.pair_rule.metrics.map((m) => ({ metric: m.metric, group_key: s(m.group_key), max_diff_pct: s(m.max_diff_pct) })),
          rank_corr_min: s(st.pair_rule.rank_corr_min), max_failed_pairs: s(st.pair_rule.max_failed_pairs) }
      : { metrics: [], rank_corr_min: '', max_failed_pairs: '' },
    offset: st.frame_offset
      ? { dx: s(st.frame_offset.dx), dy: s(st.frame_offset.dy), dz: s(st.frame_offset.dz), source: s(st.frame_offset.source) }
      : { dx: '', dy: '', dz: '', source: '' },
  }
}

function numOf(t: string): number | null {
  const v = t.trim()
  if (v === '') return null
  const n = Number(v)
  return Number.isFinite(n) ? n : NaN
}
function intList(t: string): number[] | 'bad' {
  const parts = t.split(/[,\s;]+/).map((x) => x.trim()).filter(Boolean)
  const out = parts.map(Number)
  return out.every((n) => Number.isInteger(n) && n > 0) ? [...new Set(out)].sort((a, b) => a - b) : 'bad'
}
const opt = (t: string): string | null => (t.trim() ? t.trim() : null)

/** 무리 키 대조 — 「all」(대소문자 무관 — all · ALL · All)은 늘 모든 파트(무리를 정해도 · 백엔드 angles.resolve_group 과 같은 뜻 · 무리 이름으로는 못 쓴다), 그 밖에는 폼에서 정한 무리 가운데 하나
 *  (서버는 모르는 무리도 받지만 여유가 「모르는 무리」 · 자동 판정이 「못 잼」 이라 폼이 막는다) */
function groupProblem(key: string, f: SettingsForm): string | null {
  const defined = f.groups.map((g) => g.group_key.trim()).filter(Boolean)
  if (key.toLowerCase() === 'all' || defined.includes(key)) return null
  return `무리 「${key}」 가 부품 무리에 없습니다 — ${defined.length ? `정한 무리: ${defined.join(', ')} · ` : ''}all 은 모든 파트`
}

type Built = { value?: unknown; errors: string[]; clear?: boolean }

function buildThresholds(f: SettingsForm): Built {
  const errors: string[] = []
  const out: Partial<Record<ThresholdKey, number>> = {}
  for (const k of THRESHOLD_KEYS) {
    const n = numOf(f.thresholds[k])
    if (n === null) continue
    const info = THRESHOLD_INFO[k]
    if (Number.isNaN(n)) errors.push(`${info.label}: 수가 아닙니다`)
    else if (info.min === 'gt0' && !(n > 0)) errors.push(`${info.label}: 0 보다 커야 합니다`)
    else if (info.min === 'ge0' && n < 0) errors.push(`${info.label}: 0 이상이어야 합니다`)
    else out[k] = n
  }
  return { value: out, errors }
}

function buildRequired(f: SettingsForm): Built {
  const errors: string[] = []
  const seen = new Set<string>()
  const out = f.required.map((r, i) => {
    const at = `${i + 1}번째`
    const field = r.field.trim()
    if (!field) errors.push(`${at}: 장 이름(field)이 비었습니다`)
    else if (field.length > 128) errors.push(`${at}: 장 이름이 128자를 넘습니다`)
    let parts: number[] | null = null
    if (r.parts.trim()) {
      const p = intList(r.parts)
      if (p === 'bad') errors.push(`${at}: 파트는 양의 정수를 쉼표로(비우면 모든 파트)`)
      else parts = p
    }
    const key = JSON.stringify([field.toLowerCase(), parts, r.states])
    if (field && seen.has(key)) errors.push(`${at}: 같은 장 · 파트 · 상태가 둘입니다`)
    seen.add(key)
    return { field, parts, states: r.states }
  })
  return { value: out, errors }
}

function buildGroups(f: SettingsForm): Built {
  const errors: string[] = []
  const seen = new Set<string>()
  const out = f.groups.map((g, i) => {
    const at = `${i + 1}번째 무리`
    const key = g.group_key.trim()
    if (!key) errors.push(`${at}: 무리 키가 비었습니다`)
    else if (!KEY_RE.test(key) || key.length > 64) errors.push(`${at}: 무리 키 「${key}」 — 빈칸 없이 64자까지`)
    else if (key.toLowerCase() === 'all') errors.push(`${at}: 무리 키 「${key}」 은 쓸 수 없습니다 — all 은 늘 모든 파트입니다(대소문자 무관)`)
    else if (seen.has(key)) errors.push(`${at}: 무리 키 「${key}」 가 둘입니다`)
    seen.add(key)
    const ids = intList(g.part_ids)
    if (ids === 'bad' || !ids.length) errors.push(`${at}: 파트 id 를 하나 이상(양의 정수 · 쉼표로)`)
    return { group_key: key, label: opt(g.label), part_ids: ids === 'bad' ? [] : ids, part_key: opt(g.part_key) }
  })
  return { value: out, errors }
}

function buildCriteria(f: SettingsForm): Built {
  const errors: string[] = []
  const seen = new Set<string>()
  const out = f.criteria.map((c, i) => {
    const at = `${i + 1}번째 기준`
    const axis = MARGIN_AXES.find((a) => a.key === c.metric_axis)
    if (!axis) errors.push(`${at}: 지표 축을 고르십시오`)
    let part_id: number | null = null
    let group_key: string | null = null
    if (c.target === 'part') {
      const n = Number(c.key.trim())
      if (!c.key.trim() || !Number.isInteger(n) || n <= 0) errors.push(`${at}: 파트 id 는 양의 정수`)
      else part_id = n
    } else {
      const k = c.key.trim()
      if (!k || !KEY_RE.test(k)) errors.push(`${at}: 무리 키가 비었거나 빈칸이 있습니다`)
      else {
        group_key = k
        const bad = groupProblem(k, f)
        if (bad) errors.push(`${at}: ${bad}`)
      }
    }
    const v = numOf(c.criterion_value)
    if (v === null || Number.isNaN(v) || !(v > 0)) errors.push(`${at}: 기준값은 0 보다 큰 수`)
    const fm = opt(c.failure_mode)
    const key = JSON.stringify([part_id, group_key, c.metric_axis, fm])
    if (seen.has(key)) errors.push(`${at}: 같은 대상 · 지표 축 · 고장모드가 둘입니다`)
    seen.add(key)
    return { part_id, group_key, failure_mode: fm, metric_axis: c.metric_axis, criterion_value: v ?? 0, unit: axis?.unit ?? '',
             source_platform: opt(c.source_platform), source_record_id: opt(c.source_record_id), version: opt(c.version) }
  })
  return { value: out, errors }
}

function buildSites(f: SettingsForm): Built {
  if (!f.sitesText.trim()) return { value: [], errors: [] }
  const p = parseSites(f.sitesText)
  return { value: p.rows, errors: p.errors }
}

function buildPair(f: SettingsForm): Built {
  const errors: string[] = []
  if (!f.pair.metrics.length) return { value: null, errors, clear: true }
  const metrics = f.pair.metrics.map((m, i) => {
    const v = numOf(m.max_diff_pct)
    if (!m.metric) errors.push(`${i + 1}번째 지표: 지표를 고르십시오`)
    const bad = groupProblem(m.group_key.trim() || 'all', f)
    if (bad) errors.push(`${i + 1}번째 지표: ${bad}`)
    if (v === null || Number.isNaN(v) || !(v > 0)) errors.push(`${i + 1}번째 지표: 최대 차(%)는 0 보다 큰 수`)
    return { metric: m.metric, group_key: opt(m.group_key), max_diff_pct: v ?? 0 }
  })
  const rc = numOf(f.pair.rank_corr_min)
  if (rc !== null && (Number.isNaN(rc) || rc < -1 || rc > 1)) errors.push('순위 상관 하한은 −1 ~ 1')
  const mf = numOf(f.pair.max_failed_pairs)
  if (mf !== null && (Number.isNaN(mf) || !Number.isInteger(mf) || mf < 0)) errors.push('넘은 쌍 상한은 0 이상의 정수')
  return { value: { metrics, rank_corr_min: rc ?? 0.9, max_failed_pairs: mf ?? 2 }, errors }
}

function buildOffset(f: SettingsForm): Built {
  const o = f.offset
  const vals = [o.dx, o.dy, o.dz].map(numOf)
  if (vals.every((v) => v === null) && !o.source.trim()) return { value: null, errors: [], clear: true }
  const errors: string[] = []
  if (vals.some((v) => v === null || Number.isNaN(v))) errors.push('dx · dy · dz 는 셋 다 수로 주십시오')
  return { value: { dx: vals[0] ?? 0, dy: vals[1] ?? 0, dz: vals[2] ?? 0, source: opt(o.source) }, errors }
}

const BUILD: Record<SettingSection, (f: SettingsForm) => Built> = {
  health_thresholds: buildThresholds, required_extractions: buildRequired, part_groups: buildGroups, criteria: buildCriteria,
  sites: buildSites, pair_rule: buildPair, frame_offset: buildOffset,
}

export interface PatchPlan {
  body: SettingsPatch
  /** 바뀐 구역 — 이것만 보낸다 */
  dirty: SettingSection[]
  /** 구역마다 검사 글 — 하나라도 있으면 보내지 않는다 */
  errors: Partial<Record<SettingSection, string[]>>
}

/** 폼 → PATCH 몸. 지금 값(initial)과 같은 구역은 보내지 않는다. 쌍 규칙 · 이동값은 지우는 길이 없다(PATCH 의 null 은 「그대로」) */
export function planPatch(form: SettingsForm, initial: CampaignSettings): PatchPlan {
  const base = fromSettings(initial)
  const body: Record<string, unknown> = {}
  const dirty: SettingSection[] = []
  const errors: Partial<Record<SettingSection, string[]>> = {}
  for (const sec of SETTING_SECTIONS) {
    const now = BUILD[sec](form)
    const was = BUILD[sec](base)
    if (JSON.stringify(now.value) === JSON.stringify(was.value) && JSON.stringify(now.errors) === JSON.stringify(was.errors)) continue
    if (now.clear && !was.clear) {
      errors[sec] = [sec === 'pair_rule' ? '쌍 규칙은 지울 수 없습니다 — 지표를 하나 이상 두십시오' : '이동값은 지울 수 없습니다 — dx · dy · dz 를 주십시오']
      continue
    }
    if (now.errors.length) { errors[sec] = now.errors; continue }
    dirty.push(sec)
    body[sec] = now.value
  }
  return { body: body as SettingsPatch, dirty, errors }
}

/** 서버 422 를 구역으로 — errors[] 의 loc 머리(criteria.0.unit …) 또는 글의 열쇠말. 못 가르면 '' 에 */
export function sectionsOfError(e: unknown): Record<string, string[]> {
  const i = errorInfo(e)
  const out: Record<string, string[]> = {}
  const put = (sec: string, line: string) => { (out[sec] ??= []).push(line) }
  for (const d of i.details) {
    const head = d.split(/[.:]/)[0]
    put((SETTING_SECTIONS as readonly string[]).includes(head) ? head : '', d)
  }
  if (!i.details.length) {
    const m = i.message
    const sec = /group_key/.test(m) ? 'part_groups' : /site_id/.test(m) ? 'sites' : /대상 · 지표 축/.test(m) ? 'criteria'
      : /required_extractions|field/.test(m) ? 'required_extractions' : /모르는 지표/.test(m) ? 'pair_rule' : ''
    put(sec, m)
  }
  return out
}
