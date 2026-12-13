// 캠페인 파일 읽기 — 매니페스트(런 목록) · 파트 짝 표 · 부분충격 자리를 CSV 또는 JSON 에서 API 가 받는 꼴로(줄 번호를 단 검사 글과 함께). 화면이 올리기 전에 보인다
/** 읽은 결과 — rows 는 올릴 항목, errors 는 「3행: run_key 가 비었습니다」 꼴(있으면 올리지 않는다) */
export interface Parsed<T> { rows: T[]; errors: string[]; format: 'csv' | 'json'; extra?: Record<string, unknown> }

/** CSV 한 덩이 → 줄마다 칸(따옴표 · 따옴표 안 쉼표 · 줄바꿈 · "" 이스케이프 · BOM · CRLF). 빈 줄은 뺀다 — 줄 번호는 [원래 행, 칸들] */
export function parseCsv(text: string): Array<[number, string[]]> {
  const s = text.replace(/^﻿/, '')
  const out: Array<[number, string[]]> = []
  let row: string[] = []
  let cell = ''
  let quoted = false
  let line = 1
  let start = 1
  for (let i = 0; i < s.length; i++) {
    const ch = s[i]
    if (quoted) {
      if (ch === '"') {
        if (s[i + 1] === '"') { cell += '"'; i++ } else quoted = false
      } else {
        if (ch === '\n') line++
        cell += ch
      }
      continue
    }
    if (ch === '"') quoted = true
    else if (ch === ',') { row.push(cell); cell = '' }
    else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && s[i + 1] === '\n') i++
      row.push(cell); cell = ''
      if (row.some((c) => c.trim() !== '')) out.push([start, row])
      row = []
      line++
      start = line
    } else cell += ch
  }
  row.push(cell)
  if (row.some((c) => c.trim() !== '')) out.push([start, row])
  return out
}

function looksJson(text: string): boolean {
  const t = text.replace(/^﻿/, '').trimStart()
  return t.startsWith('[') || t.startsWith('{')
}

type Kind = 'num' | 'int' | 'bool' | 'list' | 'str'
const BOOL_TRUE = new Set(['true', '1', 'yes', 'y', '참', 'o'])
const BOOL_FALSE = new Set(['false', '0', 'no', 'n', '거짓', 'x'])

/** 칸 하나를 꼴로 — 틀리면 글(오류), 빈 칸은 undefined(보내지 않는다) */
function coerce(raw: string, kind: Kind): { v?: unknown; err?: string } {
  const t = raw.trim()
  if (t === '') return {}
  if (kind === 'num' || kind === 'int') {
    const n = Number(t)
    if (!Number.isFinite(n)) return { err: `수가 아닙니다(「${t}」)` }
    if (kind === 'int' && !Number.isInteger(n)) return { err: `정수가 아닙니다(「${t}」)` }
    return { v: n }
  }
  if (kind === 'bool') {
    const l = t.toLowerCase()
    if (BOOL_TRUE.has(l)) return { v: true }
    if (BOOL_FALSE.has(l)) return { v: false }
    return { err: `참/거짓이 아닙니다(「${t}」 — true · false)` }
  }
  if (kind === 'list') return { v: t.split(/[;|]/).map((x) => x.trim()).filter(Boolean) }
  return { v: t }
}

// 머리 이름의 마디로 쓸 수 없는 낱말 — 객체의 원형(prototype)을 건드린다(「__proto__.x」 가 모든 객체에 x 를 심었다 · 검토 12-04)
const UNSAFE_SEG = new Set(['__proto__', 'constructor', 'prototype'])
export const unsafeHeader = (h: string): boolean => h.split('.').some((s) => UNSAFE_SEG.has(s))

function setPath(obj: Record<string, unknown>, path: string[], v: unknown): void {
  if (path.some((s) => UNSAFE_SEG.has(s))) return          // 머리 검사가 먼저 거른다 — 두 겹 방어
  let cur = obj
  for (const k of path.slice(0, -1)) {
    if (!Object.prototype.hasOwnProperty.call(cur, k) || typeof cur[k] !== 'object' || cur[k] === null) cur[k] = {}
    cur = cur[k] as Record<string, unknown>
  }
  cur[path[path.length - 1]] = v
}

/** CSV 표 → 객체 줄 — 머리 이름의 점(.)은 안쪽 칸(health.energy_ratio_max), 꼴은 kinds(머리 이름 → 꼴 · 없으면 글) */
function csvObjects(text: string, kinds: (col: string) => Kind): { rows: Array<[number, Record<string, unknown>]>; errors: string[]; header: string[] } {
  const lines = parseCsv(text)
  if (!lines.length) return { rows: [], errors: ['빈 파일입니다'], header: [] }
  const [, head] = lines[0]
  const header = head.map((h) => h.trim())
  const errors: string[] = []
  const dup = header.filter((h, i) => h && header.indexOf(h) !== i)
  if (dup.length) errors.push(`머리 줄에 같은 칸이 둘입니다 — ${[...new Set(dup)].join(', ')}`)
  const bad = header.filter((h) => h && unsafeHeader(h))
  if (bad.length) errors.push(`머리 줄의 칸 이름으로 쓸 수 없습니다 — ${bad.join(', ')}(__proto__ · constructor · prototype 마디)`)
  const rows: Array<[number, Record<string, unknown>]> = []
  for (const [ln, cells] of lines.slice(1)) {
    if (cells.length > header.length && cells.slice(header.length).some((c) => c.trim())) errors.push(`${ln}행: 칸이 머리 줄(${header.length})보다 많습니다`)
    const o: Record<string, unknown> = {}
    header.forEach((h, i) => {
      if (!h || unsafeHeader(h)) return
      const got = coerce(cells[i] ?? '', kinds(h))
      if (got.err) errors.push(`${ln}행 ${h}: ${got.err}`)
      else if (got.v !== undefined) setPath(o, h.split('.'), got.v)
    })
    rows.push([ln, o])
  }
  return { rows, errors, header }
}

function jsonArray(text: string, key: string): { items: unknown[]; extra: Record<string, unknown>; error?: string } {
  let data: unknown
  try { data = JSON.parse(text.replace(/^﻿/, '')) } catch (e) { return { items: [], extra: {}, error: `JSON 을 읽지 못했습니다 — ${(e as Error).message}` } }
  if (Array.isArray(data)) return { items: data, extra: {} }
  if (data && typeof data === 'object' && Array.isArray((data as Record<string, unknown>)[key])) {
    const { [key]: items, ...extra } = data as Record<string, unknown>
    return { items: items as unknown[], extra }
  }
  return { items: [], extra: {}, error: `배열이나 {"${key}": [...]} 꼴이어야 합니다` }
}

// ── 매니페스트(런 목록) ──────────────────────────────────────────────────────

export const RUNS_MAX = 5000
const RUN_KEY_RE = /^[^\s\x00-\x1f\x7f]+$/
const MANIFEST_KINDS: Record<string, Kind> = {
  pitch: 'num', roll: 'num',
  'health.normal_termination': 'bool', 'health.json_complete': 'bool', 'health.energy_ratio_max': 'num', 'health.hg_over_ie_max': 'num',
  'health.added_mass_pct_device': 'num', 'health.added_mass_pct_total': 'num', 'health.ke0_measured': 'num', 'health.ke0_expected': 'num',
  'health.contact_energy_min_mJ': 'num', 'health.nan_onset_ms': 'num',
  'extraction.d3plot_states_total': 'int', 'extraction.d3plot_states_read': 'int', 'extraction.d3plot_retained': 'bool',
  'extraction.fields_extracted': 'list', 'provenance.include_sha256': 'list',
}

function checkRuns(items: Array<[number | string, unknown]>, errors: string[]): Record<string, unknown>[] {
  const runs: Record<string, unknown>[] = []
  const seen = new Map<string, number | string>()
  for (const [at, it] of items) {
    if (!it || typeof it !== 'object' || Array.isArray(it)) { errors.push(`${at}: 런은 객체여야 합니다`); continue }
    const r = it as Record<string, unknown>
    const key = r.run_key
    if (typeof key !== 'string' || !key) errors.push(`${at}: run_key 가 비었습니다`)
    else if (!RUN_KEY_RE.test(key)) errors.push(`${at}: run_key 「${key}」 에 빈칸 · 제어 문자가 있습니다`)
    else if (key.length > 128) errors.push(`${at}: run_key 가 128자를 넘습니다`)
    else if (seen.has(key)) errors.push(`${at}: run_key 「${key}」 가 ${seen.get(key)}에도 있습니다 — 한 번에 같은 런은 하나`)
    else seen.set(key, at)
    runs.push(r)
  }
  if (runs.length > RUNS_MAX) errors.push(`런이 ${runs.length}개입니다 — 한 번에 ${RUNS_MAX}개까지 올립니다(나눠 올리십시오)`)
  if (!runs.length && !errors.length) errors.push('런이 없습니다')
  return runs
}

/** 매니페스트 — CSV(머리 run_key · doe · pitch · roll · config_generation · superseded_by · health.* · extraction.* · provenance.*) 또는
 *  JSON(런 배열 · {runs: [...]} — impacts 같은 안쪽 목록은 JSON 으로만) */
export function parseManifest(text: string): Parsed<Record<string, unknown>> {
  const errors: string[] = []
  if (looksJson(text)) {
    const j = jsonArray(text, 'runs')
    if (j.error) return { rows: [], errors: [j.error], format: 'json' }
    const runs = checkRuns(j.items.map((it, i) => [`${i + 1}번째 런`, it]), errors)
    return { rows: runs, errors, format: 'json' }
  }
  const c = csvObjects(text, (h) => MANIFEST_KINDS[h] ?? 'str')
  errors.push(...c.errors)
  if (c.header.length && !c.header.includes('run_key')) errors.push('머리 줄에 run_key 칸이 없습니다')
  const runs = checkRuns(c.rows.map(([ln, o]) => [`${ln}행`, o]), errors)
  return { rows: runs, errors, format: 'csv' }
}

// ── 파트 짝 표 ───────────────────────────────────────────────────────────────

export interface PartMapRowIn { a_pid?: number; b_pid?: number; basis: string; center_dist_mm?: number; size_rel_diff?: number; title_token_jaccard?: number; role?: string }
const MAP_KINDS: Record<string, Kind> = { a_pid: 'int', b_pid: 'int', center_dist_mm: 'num', size_rel_diff: 'num', title_token_jaccard: 'num' }

/** 짝 표 — CSV(a_pid · b_pid · basis · center_dist_mm · size_rel_diff · title_token_jaccard · role) 또는 JSON(행 배열 · {rows, from_model?, to_model?, label?}) */
export function parsePartMap(text: string): Parsed<PartMapRowIn> {
  const errors: string[] = []
  let items: Array<[string, unknown]>
  let format: 'csv' | 'json' = 'csv'
  let extra: Record<string, unknown> = {}
  if (looksJson(text)) {
    format = 'json'
    const j = jsonArray(text, 'rows')
    if (j.error) return { rows: [], errors: [j.error], format }
    extra = j.extra
    items = j.items.map((it, i) => [`${i + 1}번째 행`, it])
  } else {
    const c = csvObjects(text, (h) => MAP_KINDS[h] ?? 'str')
    errors.push(...c.errors)
    items = c.rows.map(([ln, o]) => [`${ln}행`, o])
  }
  const rows: PartMapRowIn[] = []
  for (const [at, it] of items) {
    const r = (it ?? {}) as Record<string, unknown>
    if (r.a_pid == null && r.b_pid == null) errors.push(`${at}: a_pid · b_pid 가운데 하나는 있어야 합니다`)
    for (const k of ['a_pid', 'b_pid'] as const) {
      if (r[k] != null && !(Number.isInteger(r[k]) && (r[k] as number) > 0)) errors.push(`${at}: ${k} 는 양의 정수여야 합니다`)
    }
    if (typeof r.basis !== 'string' || !r.basis.trim()) errors.push(`${at}: basis(짝 근거)가 비었습니다 — name 뿐인 짝은 비교에 쓰지 않습니다`)
    const j = r.title_token_jaccard
    if (j != null && (typeof j !== 'number' || j < 0 || j > 1)) errors.push(`${at}: title_token_jaccard 는 0 ~ 1`)
    rows.push(r as unknown as PartMapRowIn)
  }
  if (!rows.length && !errors.length) errors.push('행이 없습니다')
  return { rows, errors, format, extra }
}

// ── 부분충격 자리 ────────────────────────────────────────────────────────────

const SITE_KINDS: Record<string, Kind> = {
  col: 'int', row: 'int', x_mm: 'num', y_mm: 'num', 'impactor.mass_g': 'num', 'impactor.height_mm': 'num', 'impactor.ke_mj': 'num',
  'footprint.measured': 'bool',
}

/** 자리 표 — CSV(site_id · face · col · row · x_mm · y_mm · under_category · run_key · impactor.* · footprint.measured) 또는
 *  JSON(자리 배열 · {sites: [...]} — 자리 지표 metrics 는 JSON 으로만) */
export function parseSites(text: string): Parsed<Record<string, unknown>> {
  const errors: string[] = []
  let items: Array<[string, unknown]>
  let format: 'csv' | 'json' = 'csv'
  if (looksJson(text)) {
    format = 'json'
    const j = jsonArray(text, 'sites')
    if (j.error) return { rows: [], errors: [j.error], format }
    items = j.items.map((it, i) => [`${i + 1}번째 자리`, it])
  } else {
    const c = csvObjects(text, (h) => SITE_KINDS[h] ?? 'str')
    errors.push(...c.errors)
    items = c.rows.map(([ln, o]) => [`${ln}행`, o])
  }
  const rows: Record<string, unknown>[] = []
  const seen = new Set<string>()
  for (const [at, it] of items) {
    if (!it || typeof it !== 'object' || Array.isArray(it)) { errors.push(`${at}: 자리는 객체여야 합니다`); continue }
    const r = it as Record<string, unknown>
    if (typeof r.site_id !== 'string' || !RUN_KEY_RE.test(r.site_id)) errors.push(`${at}: site_id 가 비었거나 빈칸이 있습니다`)
    else if (seen.has(r.site_id)) errors.push(`${at}: site_id 「${r.site_id}」 가 둘입니다`)
    else seen.add(r.site_id)
    if (r.face != null && r.face !== 'TOP' && r.face !== 'BOT') errors.push(`${at}: face 는 TOP · BOT 가운데 하나`)
    rows.push(r)
  }
  return { rows, errors, format }
}
