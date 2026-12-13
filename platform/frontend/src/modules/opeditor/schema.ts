// op 편집기의 키 표 — 카탈로그(params · keys)로 키 나무를 짓고 값 꼴 · 모르는 키 · 필수 키를 견준다(브라우저 경고는 이 한 자리에서 나온다)
//
// 규칙(사용자 결정 「키를 아는 편집기」 · 콘솔 UX 계획 U4).
// - 출처는 카탈로그 하나 — op 마다 손으로 짠 폼이 없다. 새 키는 catalog_data.json 에 적으면 저절로 따라온다.
// - 여기서 나오는 것은 **경고**뿐이다. 막는 것은 서버(kooremapper_core.catalog.validate_args — POST /operations/{op}/validate)가
//   거절하는 것과, 글이 YAML 로 읽히지 않아 보낼 인자가 없는 것뿐이다.
// - 모르는 키 경고는 바이너리의 D12(「[op] 모르는 키 X (비슷한 키: Y)」 · include/util/YamlUnknownKey.h)와 같은 뜻 · 같은 거리 셈이다.
import yaml from 'js-yaml'
import type { OperationDetail, OperationKey, OperationParam } from '@/shared/api/types'

export type BaseType = 'string' | 'number' | 'integer' | 'boolean' | 'enum' | 'file' | 'array' | 'object'
const BASE: readonly BaseType[] = ['string', 'number', 'integer', 'boolean', 'enum', 'file', 'array', 'object']
/** 카탈로그의 꼴 이름 가운데 기본 꼴이 아닌 것 — 조용히 버리지 않고 읽은 꼴을 남긴다(int 는 integer 의 오타 같은 꼴) */
const ALIAS: Record<string, BaseType> = { int: 'integer', output: 'string', config: 'object' }

export interface KeyDef {
  path: string
  rawType: string
  /** 받는 꼴(섞인 꼴은 여럿) — 비면 꼴을 재지 않는다(모르는 꼴 이름) */
  types: BaseType[]
  required: boolean
  desc: string
  default?: unknown
  /** 허용값(enum · values · choices) — 글로 견준다 */
  values?: string[]
  pattern?: string
  /** 파트 번호를 가리키는 키 — 덱의 파트에서 고른다 */
  pid: boolean
  /** 출력 이름 — 세션 파일에서 고르지 않는다 */
  output: boolean
}

export interface KNode {
  def?: KeyDef
  children: Map<string, KNode>
  /** 목록 항목의 키 표 */
  item?: KNode
}

/** 키 표를 읽다 고쳐 읽은 것(꼴 이름 · 겹친 경로) — 시험 · 보고가 센다 */
export interface SchemaNote { path: string; note: string }

const newNode = (): KNode => ({ children: new Map() })

/** 'string|integer' → ['string', 'integer'] · 'int' → ['integer'](고쳐 읽음) · 모르는 이름은 버리지 않고 남긴다 */
export function parseType(raw: string): { types: BaseType[]; unknown: string[]; aliased: string[] } {
  const types: BaseType[] = []
  const unknown: string[] = []
  const aliased: string[] = []
  for (const part of String(raw || '').split('|').map((x) => x.trim().toLowerCase()).filter(Boolean)) {
    if ((BASE as readonly string[]).includes(part)) types.push(part as BaseType)
    else if (ALIAS[part]) { types.push(ALIAS[part]); aliased.push(part) }
    else unknown.push(part)
  }
  return { types: unknown.length ? [] : [...new Set(types)], unknown, aliased }
}

// 파트 번호를 가리키는 키 — 이름으로 가린다(pid · pids · target_pid · source_pid · fsi_pids …, part 는 정수 꼴일 때). 새 파트 번호를
// 짓는 키(output_pid · new_pid · pid_start · cohesive_part_id)는 고르기 목록이 뜻이 없어 뺀다.
const PID_LEAF = /^(?:(?:target|source|fsi|slave|master)_)?pids?$/i
export function isPidKey(leaf: string, types: BaseType[]): boolean {
  return PID_LEAF.test(leaf) || (leaf === 'part' && types.includes('integer'))
}
const OUTPUT_LEAF = /(^|_)output(_|$)|^out$/i
// 입력 파일 이름을 받는 키 — 꼴이 file 이면, 그리고 키 표가 string 으로 적은 같은 이름(contact · load · boundary … 의 model 아홉)도 고르기
// 목록에는 세션 파일을 낸다(고르기는 제안일 뿐이다). 「세션에 없는 파일」 경고는 꼴이 file 인 키만(키 표대로)
const INPUT_FILE_LEAF = /^(model|base_model|input|mesh|deck|ref|reference)$|_(file|mesh|deck)$/i
export function offersFiles(d: KeyDef): boolean {
  return !d.output && (d.types.includes('file') || (INPUT_FILE_LEAF.test(leafOf(d.path)) && d.types.includes('string')))
}

function leafOf(path: string): string {
  const segs = path.replace(/\[\]/g, '').split('.')
  return segs[segs.length - 1] ?? ''
}

function defFromKey(k: OperationKey, notes: SchemaNote[]): KeyDef {
  const t = parseType(k.type)
  if (t.aliased.length) notes.push({ path: k.path, note: `꼴 「${k.type}」 을 ${t.types.join('|')} 로 읽었습니다` })
  if (t.unknown.length) notes.push({ path: k.path, note: `모르는 꼴 「${k.type}」 — 꼴을 재지 않습니다` })
  const leaf = leafOf(k.path)
  return {
    path: k.path, rawType: k.type, types: t.types, required: !!k.required, desc: k.desc ?? '',
    default: k.default ?? undefined, values: k.values?.length ? k.values.map(String) : undefined,
    pid: isPidKey(leaf, t.types), output: OUTPUT_LEAF.test(leaf) && !t.types.includes('boolean'),
  }
}

/** 'contacts[].slave.pid' → ['contacts', '[]', 'slave', 'pid'] */
export function splitPath(path: string): string[] {
  const out: string[] = []
  for (const s of path.split('.')) {
    const m = /^(.*?)((?:\[\])*)$/.exec(s)!
    if (m[1]) out.push(m[1])
    for (let i = 0; i < m[2].length / 2; i++) out.push('[]')
  }
  return out
}

/** 키 표 → 나무. 'X[]' 의 정의는 X 에 따로 정의가 없으면 목록 자체(contacts[] — 「List of …」), 있으면 항목(loads[].curve[] — 「Single
 *  curve point」)의 것이다. 같은 경로가 둘이면 앞의 것을 쓰고 남긴다. */
export function buildKeyTree(keys: OperationKey[] | undefined | null): { root: KNode; notes: SchemaNote[] } {
  const notes: SchemaNote[] = []
  const root = newNode()
  root.def = { path: '', rawType: 'object', types: ['object'], required: true, desc: '', pid: false, output: false }
  const all = new Set((keys ?? []).map((k) => k.path))
  for (const k of keys ?? []) {
    const segs = splitPath(k.path)
    let cur = root
    let parent: KNode | null = null
    for (const s of segs) {
      parent = cur
      if (s === '[]') cur = cur.item ??= newNode()
      else {
        let nx = cur.children.get(s)
        if (!nx) { nx = newNode(); cur.children.set(s, nx) }
        cur = nx
      }
    }
    let target = cur
    if (segs[segs.length - 1] === '[]' && parent && !all.has(k.path.slice(0, -2))) target = parent
    if (target.def) { notes.push({ path: k.path, note: '같은 자리를 둘 적었습니다 — 앞의 것을 씁니다' }); continue }
    target.def = defFromKey(k, notes)
  }
  return { root, notes }
}

/** 경로 조각으로 나무를 따라간다('[]' 는 항목) — 없으면 undefined */
export function resolve(root: KNode, segs: string[]): KNode | undefined {
  let cur: KNode | undefined = root
  for (const s of segs) {
    if (!cur) return undefined
    cur = s === '[]' ? cur.item : cur.children.get(s)
  }
  return cur
}

/** 묶음(키: 값) 자리의 키를 재는가 — 정한 자식이 없는 묶음(「same shape as …」)은 열린 자리라 모르는 키를 말하지 않는다 */
export function isClosed(n: KNode | undefined): boolean {
  return !!n && n.children.size > 0
}

// ── 바이너리 D12 와 같은 「비슷한 키」 셈(include/util/YamlUnknownKey.h 그대로) ─────────────────────────────

/** 대소문자를 무시한 다메라우-레벤슈타인 거리(이웃 두 글자 바꿈도 1) */
export function keyDistance(a0: string, b0: string): number {
  const a = a0.toLowerCase()
  const b = b0.toLowerCase()
  const n = a.length
  const m = b.length
  const d: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0))
  for (let i = 0; i <= n; i++) d[i][0] = i
  for (let j = 0; j <= m; j++) d[0][j] = j
  for (let i = 1; i <= n; i++) {
    for (let j = 1; j <= m; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost)
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1)
    }
  }
  return d[n][m]
}

/** 가장 가까운 아는 키 — 키 길이 4 이하 1 · 8 이하 2 · 그 위 3 글자 안일 때만. 거리가 같으면 앞 차례 */
export function closestKey(key: string, known: string[]): string {
  const limit = key.length <= 4 ? 1 : key.length <= 8 ? 2 : 3
  let best = ''
  let bestD = limit + 1
  for (const k of known) {
    if (k === key) continue
    const dd = keyDistance(key, k)
    if (dd < bestD) { bestD = dd; best = k }
  }
  return best
}

export function unknownKeyMessage(key: string, known: string[]): string {
  const near = closestKey(key, known)
  return `모르는 키 ${key}${near ? ` (비슷한 키: ${near})` : ''}`
}

// ── 값 꼴 ─────────────────────────────────────────────────────────────────────────────────────────────

export const isMap = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v)

const TYPE_KO: Record<BaseType, string> = {
  string: '글', number: '수', integer: '정수', boolean: '참거짓(true/false)', enum: '고르는 값', file: '파일 이름', array: '목록', object: '묶음(키: 값)',
}

function typeOk(t: BaseType, v: unknown): boolean {
  switch (t) {
    // 글 칸은 바이너리가 줄의 글자로 읽는다 — 수 · 참거짓도 글로 쓰인다
    case 'string': case 'enum': return typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean'
    case 'file': return typeof v === 'string'
    case 'number': return typeof v === 'number' && Number.isFinite(v)
    case 'integer': return typeof v === 'number' && Number.isInteger(v)
    case 'boolean': return typeof v === 'boolean'
    case 'array': return Array.isArray(v)
    case 'object': return isMap(v)
  }
}

function describe(v: unknown): string {
  if (v === null || v === undefined) return '빈 값'
  if (Array.isArray(v)) return '목록'
  if (isMap(v)) return '묶음'
  if (typeof v === 'boolean') return `참거짓 ${v}`
  if (typeof v === 'number') return `수 ${v}`
  return `글 「${String(v).slice(0, 40)}」`
}

// 바이너리(cpp-int-1203 · include/util/YamlLogicalLines.h yamlIsPathOrTextKey)가 푼 값에 제어 문자가 들면 rc 1 로 막는 키 — 파일 이름 ·
// 경로 · 카드 글. 편집기는 경고로 알린다(서버는 받고 바이너리가 거절한다 — 큰따옴표 안의 \t · \n 은 이스케이프로 풀린다).
const TEXT_KEYS = new Set(['model', 'base_model', 'output', 'input', 'mesh', 'file', 'deck', 'plan', 'report', 'fragment', 'fragment_map',
  'range_diff', 'entities', 'old_deck', 'new_deck', 'reference', 'ref', 'curve', 'groups', 'folded', 'material_db', 'dynain', 'dat',
  'flat_detail', 'detail_flat', 'flat_stack', 'bent', 'bent_shell', 'shell_bent', 'compare', 'free_output', 'include',
  'title', 'part_title', 'name', 'title_prefix', 'heading', 'keyword', 'keywords'])
const TEXT_TAILS = ['_file', '_path', '_dir', '_deck', '_mesh', '_title', '_prefix']
export function isPathOrTextKey(leaf: string): boolean {
  return TEXT_KEYS.has(leaf) || TEXT_TAILS.some((t) => leaf.length > t.length && leaf.endsWith(t))
}
// eslint-disable-next-line no-control-regex
const CONTROL = /[\x00-\x1f\x7f]/

export interface ValueCtx {
  /** 세션의 입력 파일 이름(있으면 파일 칸이 세션에 있나 견준다) */
  files?: string[]
}

/** 값 하나를 키 정의와 견준다 → 경고 글들(없으면 빈 목록). 목록 · 묶음의 안쪽은 부르는 쪽이 따라간다 */
export function checkValue(def: KeyDef | undefined, v: unknown, ctx: ValueCtx = {}, leaf = '', shape: BaseType[] = []): string[] {
  if (!def) return []
  const out: string[] = []
  // 키 표가 아래 키(묶음) · 항목(목록)을 적은 자리는 그 꼴도 받는다 — 표가 스스로 그 꼴을 말한다(tetremesh iterate: 참거짓이자 구역)
  const types = def.types.length ? [...new Set([...def.types, ...shape])] : []
  if (v === null || v === undefined) {
    if (types.length && !types.some((t) => t === 'object' || t === 'array')) out.push('값이 비었습니다')
    return out
  }
  if (types.length && !types.some((t) => typeOk(t, v))) {
    out.push(`꼴이 다릅니다 — ${types.map((t) => TYPE_KO[t]).join(' 또는 ')} 칸에 ${describe(v)}`)
    return out
  }
  const scalar = typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean'
  if (scalar && def.values?.length && !def.values.includes(String(v))) {
    out.push(`허용값 밖 「${String(v)}」 — ${def.values.slice(0, 12).join(' · ')}${def.values.length > 12 ? ` 외 ${def.values.length - 12}` : ''}`)
  }
  if (typeof v === 'string' && def.pattern) {
    let re: RegExp | null = null
    try { re = new RegExp(def.pattern) } catch { re = null }
    if (re && !re.test(v)) out.push(`꼴이 맞지 않습니다 — ${def.pattern}`)
  }
  if (typeof v === 'string' && def.types.includes('file') && !def.output && ctx.files && v && !ctx.files.includes(v)) {
    out.push(`세션에 없는 파일 「${v}」 — 먼저 올리거나 목록에서 고르십시오`)
  }
  if (typeof v === 'string' && CONTROL.test(v) && isPathOrTextKey(leaf || leafOf(def.path))) {
    out.push('값에 제어 문자(줄바꿈 · 탭 등)가 있습니다 — 바이너리가 rc 1 로 거절합니다. 큰따옴표 안의 \\t · \\n 은 풀립니다 — Windows 경로는 작은따옴표로 쓰십시오')
  }
  return out
}

// ── op 하나의 편집 모형 — 칸(스칼라 인자)과 YAML 문서(설정 · 목록 · 묶음 인자) ─────────────────────────

export interface FieldSpec {
  param: OperationParam
  def: KeyDef
  /** 서버가 고르기 목록을 강제하는가(enum — 스키마에 든다). choices · 키 표 values 는 경고만 */
  strict: boolean
}

export interface DocSpec {
  param: OperationParam
  /** 이 문서의 뿌리 — 설정이면 키 표 전체, 목록 · 묶음 인자면 그 yaml_path 의 자리 */
  root: KNode
  kind: 'config' | 'array' | 'object'
}

export interface OpModel {
  fields: FieldSpec[]
  docs: DocSpec[]
  notes: SchemaNote[]
}

function paramDef(p: OperationParam, keyNode: KNode | undefined, notes: SchemaNote[]): KeyDef {
  const t = parseType(p.type)
  if (t.unknown.length) notes.push({ path: p.name, note: `모르는 인자 꼴 「${p.type}」 — 꼴을 재지 않습니다` })
  const kd = keyNode?.def
  const values = p.enum?.length ? p.enum.map(String) : p.choices?.length ? p.choices.map(String) : kd?.values
  const leaf = leafOf(p.yaml_path || p.name)
  return {
    path: p.name, rawType: p.type, types: t.types, required: !!p.required, desc: p.description ?? '',
    default: p.default ?? kd?.default ?? undefined, values, pattern: p.pattern ?? undefined,
    pid: isPidKey(leaf, t.types.length ? t.types : kd?.types ?? []),
    output: p.type === 'output' || p.role === 'output',
  }
}

/** 카탈로그 한 op → 편집 모형. config 꼴 인자는 키 표 전체를 뿌리로(자유 형식 · 구조 · 자리 인자 모두), 목록 · 묶음 인자는 그 yaml_path
 *  자리를, 나머지는 칸으로. 자리 인자 op(map …)의 키 표는 플랫폼이 쓰지 않는 YAML 꼴을 적은 것이라 config 인자가 없으면 쓰지 않는다. */
export function opModel(op: Pick<OperationDetail, 'params' | 'keys'>): OpModel {
  const { root, notes } = buildKeyTree(op.keys)
  const fields: FieldSpec[] = []
  const docs: DocSpec[] = []
  for (const p of op.params ?? []) {
    if (p.type === 'config' || p.role === 'config') {
      docs.push({ param: p, root: root.children.size ? root : openRoot('object'), kind: 'config' })
    } else if (p.type === 'array' || p.type === 'object') {
      const at = resolve(root, splitPath(p.yaml_path || p.name))
      const node: KNode = at ?? newNode()
      if (!node.def) node.def = paramDef(p, undefined, notes)
      docs.push({ param: p, root: node, kind: p.type })
    } else {
      const keyNode = p.yaml_path ? resolve(root, splitPath(p.yaml_path)) : undefined
      fields.push({ param: p, def: paramDef(p, keyNode, notes), strict: !!p.enum?.length || !!p.pattern })
    }
  }
  return { fields, docs, notes }
}

function openRoot(kind: 'object'): KNode {
  return { children: new Map(), def: { path: '', rawType: kind, types: [kind], required: true, desc: '', pid: false, output: false } }
}

// ── 인자 ↔ 편집기 ──────────────────────────────────────────────────────────────────────────────────────

const isScalar = (x: unknown) => x === null || ['string', 'number', 'boolean'].includes(typeof x)
const dumpOpts = (flowLevel: number) => ({ schema: yaml.CORE_SCHEMA, lineWidth: -1, noRefs: true, flowLevel })

/** 편집기가 보이는 YAML(예제 · 다시 돌리기의 값). 빈 값은 빈 글.
 *  바이너리 설명서 · 플랫폼이 쓰는 설정 꼴(kooremapper_core.argbuild 의 _KDumper)과 같게 — 묶음은 블록, 스칼라만 든 목록은 한 줄
 *  `[0, 0, -1]`, 묶음이 든 목록은 들여 쓴 `- `. 스칼라의 따옴표 · 여러 줄 글(`|`)은 js-yaml 이 정한다 */
export function dumpDoc(v: unknown): string {
  if (v === undefined || v === null) return ''
  if (!isMap(v) && !Array.isArray(v)) return yaml.dump(v, dumpOpts(-1))
  const lines = isMap(v) ? dumpMap(v, 0) : dumpSeq(v, 0)
  return lines.join('\n') + '\n'
}

function reindent(text: string, pad: string): string[] {
  return text.replace(/\n$/, '').split('\n').map((l) => pad + l)
}

function dumpMap(m: Record<string, unknown>, indent: number): string[] {
  const pad = ' '.repeat(indent)
  const out: string[] = []
  for (const [k, val] of Object.entries(m)) {
    if (isMap(val) && Object.keys(val).length) {
      out.push(...reindent(yaml.dump({ [k]: null }, dumpOpts(-1)), pad).map((l) => l.replace(/ null$/, '')), ...dumpMap(val, indent + 2))
    } else if (Array.isArray(val) && val.length && !val.every(isScalar)) {
      out.push(...reindent(yaml.dump({ [k]: null }, dumpOpts(-1)), pad).map((l) => l.replace(/ null$/, '')), ...dumpSeq(val, indent + 2))
    } else {
      // 한 줄 목록만 흐름 꼴 — 글은 블록 글(`|`)을 쓸 수 있게 흐름 밖에서
      out.push(...reindent(yaml.dump({ [k]: val }, dumpOpts(Array.isArray(val) ? 1 : -1)), pad))
    }
  }
  return out
}

function dumpSeq(a: unknown[], indent: number): string[] {
  const pad = ' '.repeat(indent)
  const out: string[] = []
  for (const it of a) {
    if (isMap(it) && Object.keys(it).length) {
      const sub = dumpMap(it, indent + 2)
      out.push(`${pad}- ${sub[0].trimStart()}`, ...sub.slice(1))
    } else if (Array.isArray(it) && it.length && !it.every(isScalar)) {
      out.push(`${pad}-`, ...dumpSeq(it, indent + 2))
    } else {
      out.push(...reindent(yaml.dump([it], dumpOpts(Array.isArray(it) ? 1 : -1)), pad))
    }
  }
  return out
}

/** YAML 글 → 값. 타임스탬프 · 병합 같은 확장 없이 YAML 1.2 core(보내는 것은 JSON 이다 — 날짜 글이 Date 가 되지 않게) */
export function loadDoc(text: string): unknown {
  return yaml.load(text, { schema: yaml.CORE_SCHEMA })
}

export interface UnsafeValue { from: number; to: number; line: number; message: string }
const INT_TAG = 'tag:yaml.org,2002:int'
const FLOAT_TAG = 'tag:yaml.org,2002:float'

/** 인자(JSON)로 옮기면 조용히 값이 바뀌는 YAML — 편집기 오류로 막는다(검토 12-04 · 고른 길 「막는다」). 무한 · 숫자 아님(.inf · .nan →
 *  null), 2^53 을 넘는 정수(자릿수가 깎인다), 병합 키 「<<」(YAML 1.2 core 에서는 글자 키라 병합되지 않고 「<<」 칸으로 간다). 읽은 값에서는
 *  1e20(실수)과 100000000000000000000(정수)을 가를 수 없어 js-yaml 의 읽기 사건(listener — 낱말의 꼴 · 원문 자리)으로 잰다. 읽히지 않는
 *  글은 빈 목록(그 오류는 읽기가 말한다) */
export function unsafeValues(text: string): UnsafeValue[] {
  const out: UnsafeValue[] = []
  const opens: number[] = []
  let mergeKey: { from: number; to: number } | null = null
  const lineAt = (pos: number) => text.slice(0, pos).split('\n').length
  const push = (from: number, to: number, message: string) => out.push({ from, to, line: lineAt(from), message })
  try {
    yaml.load(text, {
      schema: yaml.CORE_SCHEMA,
      listener(ev, st) {
        if (ev === 'open') { opens.push(st.position); return }
        const start = opens.pop() ?? 0
        const raw = text.slice(start, st.position)
        const from = start + (raw.length - raw.trimStart().length)
        const to = Math.max(from, start + raw.trimEnd().length)
        const word = text.slice(from, to)
        const tag = (st as yaml.State & { tag?: string }).tag
        if (st.kind === 'scalar') {
          if (tag === INT_TAG && typeof st.result === 'number' && !Number.isSafeInteger(st.result)) {
            push(from, to, `정수 ${word} 는 2^53 을 넘어 인자(JSON)로 옮기면 자릿수가 바뀝니다 — 글로 보내려면 따옴표로 감싸십시오`)
          } else if (tag === FLOAT_TAG && typeof st.result === 'number' && !Number.isFinite(st.result)) {
            push(from, to, `${word} 는 인자(JSON)로 옮길 수 없습니다(null 이 됩니다) — 수로 적으십시오`)
          } else if (st.result === '<<' && tag === '?') {
            mergeKey = { from, to }                                    // 이 낱말이 묶음의 키였는지는 그 묶음이 닫힐 때 본다
          }
        } else if (st.kind === 'mapping' && st.result && Object.prototype.hasOwnProperty.call(st.result, '<<')) {
          const at = mergeKey ?? { from, to }
          push(at.from, at.to, '병합 키 「<<」 는 쓸 수 없습니다 — YAML 1.2 에서는 글자 키라 병합되지 않고 「<<」 칸으로 보내집니다. 키를 풀어 적으십시오')
          mergeKey = null
        }
      },
    })
  } catch {
    return []
  }
  return out
}

export interface EditorValues {
  fields: Record<string, unknown>
  docs: Record<string, string>
}

/** 인자(예제 · 다시 돌리기) → 칸 값과 문서 글 */
export function editorValuesFromArgs(model: OpModel, args: Record<string, unknown> | null | undefined): EditorValues {
  const a = args ?? {}
  const fields: Record<string, unknown> = {}
  for (const f of model.fields) if (a[f.param.name] !== undefined) fields[f.param.name] = a[f.param.name]
  const docs: Record<string, string> = {}
  for (const d of model.docs) docs[d.param.name] = dumpDoc(a[d.param.name])
  return { fields, docs }
}

export interface DocError { param: string; message: string; line?: number }

/** 칸 값과 문서 글 → 보낼 인자. 읽히지 않는 문서는 오류(보낼 값이 없다) — 빈 문서는 인자를 뺀다 */
export function argsFromEditor(model: OpModel, v: EditorValues): { args: Record<string, unknown>; errors: DocError[] } {
  const args: Record<string, unknown> = {}
  const errors: DocError[] = []
  for (const f of model.fields) {
    const x = v.fields[f.param.name]
    if (x !== undefined && x !== '') args[f.param.name] = x
  }
  for (const d of model.docs) {
    const text = v.docs[d.param.name] ?? ''
    if (!text.trim()) continue
    try {
      const val = loadDoc(text)
      if (val === null || val === undefined) continue
      if (d.kind === 'config' && !isMap(val)) {
        errors.push({ param: d.param.name, message: '설정은 「키: 값」 묶음이어야 합니다' })
        continue
      }
      // 인자로 옮기면 값이 바뀌는 YAML(.inf · .nan · 2^53 넘는 정수 · 병합 키)은 보내지 않는다 — 조용히 바꾸지 않는다
      const unsafe = unsafeValues(text)
      if (unsafe.length) {
        errors.push({ param: d.param.name, message: unsafe[0].message, line: unsafe[0].line })
        continue
      }
      args[d.param.name] = val
    } catch (e) {
      const mark = (e as { mark?: { line?: number } }).mark
      errors.push({ param: d.param.name, message: yamlReason(e), line: mark?.line != null ? mark.line + 1 : undefined })
    }
  }
  return { args, errors }
}

/** js-yaml 오류의 까닭 한 줄(줄 그림은 뺀다) */
export function yamlReason(e: unknown): string {
  const r = (e as { reason?: string }).reason
  return `YAML 을 읽지 못했습니다 — ${r || (e as Error).message?.split('\n')[0] || '알 수 없는 오류'}`
}

// ── 칸(스칼라 인자) 경고 ──────────────────────────────────────────────────────────────────────────────

export interface FieldWarning { param: string; message: string }

/** 칸 값의 경고 — 서버가 거절하는 꼴(필수 빠짐 · enum · pattern · 모르는 인자)은 서버 검사가 오류로 말하고, 여기서는 힌트만 낸다.
 *  빈 칸은 말하지 않는다(필수는 이름표의 * · 빠지면 서버 검사가 말한다) */
export function fieldWarnings(model: OpModel, values: Record<string, unknown>, ctx: ValueCtx = {}): FieldWarning[] {
  const out: FieldWarning[] = []
  for (const f of model.fields) {
    const v = values[f.param.name]
    if (v === undefined || v === '') continue
    for (const m of checkValue(f.def, v, ctx, leafOf(f.param.yaml_path || f.param.name))) out.push({ param: f.param.name, message: m })
  }
  return out
}
