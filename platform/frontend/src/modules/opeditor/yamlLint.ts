// op 편집기의 YAML 읽기 — 글을 키 나무와 견줘 자리가 붙은 경고 · 오류를 내고(lintDoc), 커서 자리의 키 경로 · 고를 것을 셈한다(completeAt)
//
// 값은 js-yaml(YAML 1.2 core — 보내는 인자와 같은 읽기)로, 자리는 Lezer YAML 나무(@codemirror/lang-yaml)로 잡는다. 오류는 YAML 로 읽히지
// 않을 때(보낼 인자가 없다)와 설정 뿌리가 묶음이 아닐 때뿐 — 나머지는 모두 경고다(schema.ts 머리글).
import { yamlLanguage } from '@codemirror/lang-yaml'
import {
  checkValue, isClosed, isMap, loadDoc, offersFiles, resolve, unknownKeyMessage, unsafeValues, yamlReason,
  type BaseType, type DocSpec, type KNode, type KeyDef, type ValueCtx,
} from './schema'

type SNode = ReturnType<typeof yamlLanguage.parser.parse>['topNode']

export interface Diag {
  from: number
  to: number
  severity: 'error' | 'warning'
  message: string
  /** 1 부터 */
  line: number
}

export interface PartRef { pid: number; title: string; file: string }

export interface EditorCtx extends ValueCtx {
  parts?: PartRef[]
}

function lineOf(text: string, pos: number): number {
  let n = 1
  for (let i = 0; i < pos && i < text.length; i++) if (text.charCodeAt(i) === 10) n++
  return n
}

function firstLineEnd(text: string, from: number, to: number): number {
  const nl = text.indexOf('\n', from)
  return nl < 0 ? to : Math.min(nl, to)
}

const VALUE_NAMES = new Set(['BlockMapping', 'FlowMapping', 'BlockSequence', 'FlowSequence', 'Literal', 'QuotedLiteral', 'BlockLiteral',
  'Tagged', 'Anchored', 'Alias'])

function unwrap(n: SNode | null): SNode | null {
  let cur = n
  while (cur && (cur.name === 'Tagged' || cur.name === 'Anchored')) {
    let inner: SNode | null = null
    for (let c = cur.firstChild; c; c = c.nextSibling) if (VALUE_NAMES.has(c.name)) inner = c
    cur = inner
  }
  return cur
}

function keyText(text: string, keyNode: SNode): string {
  const raw = text.slice(keyNode.from, keyNode.to).trim()
  if (keyNode.firstChild?.name === 'QuotedLiteral') {
    try { return String(loadDoc(raw)) } catch { return raw.slice(1, -1) }
  }
  return raw
}

interface PairRef { key: string; keyNode: SNode; value: SNode | null }

function pairsOf(text: string, n: SNode | null): PairRef[] {
  if (!n || (n.name !== 'BlockMapping' && n.name !== 'FlowMapping')) return []
  const out: PairRef[] = []
  for (let p = n.firstChild; p; p = p.nextSibling) {
    if (p.name !== 'Pair') continue
    const k = p.getChild('Key')
    if (!k) continue
    let value: SNode | null = null
    for (let c = p.firstChild; c; c = c.nextSibling) if (c !== k && VALUE_NAMES.has(c.name)) value = c
    out.push({ key: keyText(text, k), keyNode: k, value })
  }
  return out
}

function itemsOf(n: SNode | null): (SNode | null)[] {
  if (!n || (n.name !== 'BlockSequence' && n.name !== 'FlowSequence')) return []
  const out: (SNode | null)[] = []
  for (let it = n.firstChild; it; it = it.nextSibling) {
    if (it.name !== 'Item') continue
    let v: SNode | null = null
    for (let c = it.firstChild; c; c = c.nextSibling) if (VALUE_NAMES.has(c.name)) v = c
    out.push(v)
  }
  return out
}

function topValue(tree: ReturnType<typeof yamlLanguage.parser.parse>): SNode | null {
  const doc = tree.topNode.getChild('Document')
  if (!doc) return null
  for (let c = doc.firstChild; c; c = c.nextSibling) if (VALUE_NAMES.has(c.name)) return c
  return null
}

/** 문서 하나를 견준다 → 자리가 붙은 진단(오류 · 경고). 빈 글은 빈 목록(그 인자를 보내지 않는다) */
export function lintDoc(text: string, doc: Pick<DocSpec, 'root' | 'kind'>, ctx: EditorCtx = {}): Diag[] {
  if (!text.trim()) return []
  const out: Diag[] = []
  let parsed: unknown
  try {
    parsed = loadDoc(text)
  } catch (e) {
    const pos = Math.min(Math.max(0, (e as { mark?: { position?: number } }).mark?.position ?? 0), text.length)
    return [{ from: pos, to: Math.min(text.length, pos + 1), severity: 'error', message: yamlReason(e), line: lineOf(text, pos) }]
  }
  if (parsed === null || parsed === undefined) return []
  if (doc.kind === 'config' && !isMap(parsed)) {
    return [{ from: 0, to: firstLineEnd(text, 0, text.length), severity: 'error', message: '설정은 「키: 값」 묶음이어야 합니다', line: 1 }]
  }
  // 인자로 옮기면 값이 바뀌는 낱말 — 오류(보내기를 막는다 · argsFromEditor 와 같은 셈)
  for (const u of unsafeValues(text)) out.push({ from: u.from, to: Math.max(u.to, u.from + 1), severity: 'error', message: u.message, line: u.line })
  const push = (from: number, to: number, message: string) =>
    out.push({ from, to: Math.max(to, from), severity: 'warning', message, line: lineOf(text, from) })
  const top = topValue(yamlLanguage.parser.parse(text))

  const walk = (raw: SNode | null, v: unknown, kn: KNode, leaf: string, fb: [number, number]) => {
    const sn = unwrap(raw)
    const at: [number, number] = sn ? [sn.from, firstLineEnd(text, sn.from, sn.to)] : fb
    const shape: BaseType[] = [...(kn.children.size ? ['object' as const] : []), ...(kn.item ? ['array' as const] : [])]
    const msgs = checkValue(kn.def, v, ctx, leaf, shape)
    for (const m of msgs) push(at[0], at[1], m)
    if (msgs.some((m) => m.startsWith('꼴이 다릅니다'))) return
    if (isMap(v)) {
      const pairs = pairsOf(text, sn)
      const known = [...kn.children.keys()]
      const closed = isClosed(kn)
      for (const [k, val] of Object.entries(v)) {
        const pr = pairs.find((p) => p.key === k)
        const kAt: [number, number] = pr ? [pr.keyNode.from, pr.keyNode.to] : at
        const child = kn.children.get(k)
        if (!child) {
          if (closed) push(kAt[0], kAt[1], unknownKeyMessage(k, known))
          continue
        }
        walk(pr?.value ?? null, val, child, k, kAt)
      }
      // 빠진 필수 키는 말하지 않는다 — 키 표의 required 는 한 꼴(낱 op 의 맨 위 키)을 적은 것이라 operations[] 꼴 · 항목 꼴마다 다르다(예제
      // 열일곱 줄이 거짓 경고였다). 고르기 목록이 「필수」 를 앞에 보이고, 빠지면 서버 · 바이너리가 말한다
    } else if (Array.isArray(v) && kn.item) {
      const items = itemsOf(sn)
      v.forEach((x, i) => walk(items[i] ?? null, x, kn.item!, leaf, items[i] ? [items[i]!.from, items[i]!.to] : at))
    }
  }
  walk(top, parsed, doc.root, '', [0, firstLineEnd(text, 0, text.length)])
  return out.sort((a, b) => a.from - b.from)
}

// ── 고르기(자동 완성) ──────────────────────────────────────────────────────────────────────────────────

interface Shape { blank: boolean; inBlock: boolean; dashes: number[]; keyCol: number; key: string | null; afterColon: number; block: boolean }

const KEY_RE = /^("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s#'"{[\]},:&*!|>%@`-][^:#]*?|-[^\s:#][^:#]*?)\s*:(?=\s|$)/

function shapeOf(line: string): Omit<Shape, 'inBlock'> {
  let i = 0
  while (line[i] === ' ') i++
  if (i >= line.length || line[i] === '#') return { blank: true, dashes: [], keyCol: i, key: null, afterColon: -1, block: false }
  const dashes: number[] = []
  while (line[i] === '-' && (i + 1 >= line.length || line[i + 1] === ' ')) {
    dashes.push(i)
    i++
    while (line[i] === ' ') i++
  }
  const m = KEY_RE.exec(line.slice(i))
  if (!m) return { blank: false, dashes, keyCol: i, key: null, afterColon: -1, block: false }
  let key = m[1].trim()
  if (key.startsWith('"') || key.startsWith("'")) { try { key = String(loadDoc(key)) } catch { key = key.slice(1, -1) } }
  const rest = line.slice(i + m[0].length).trim()
  return { blank: false, dashes, keyCol: i, key, afterColon: i + m[0].length, block: /^[|>][-+0-9]*\s*(#.*)?$/.test(rest) }
}

/** 줄마다 꼴 — 블록 글(`key: |`)의 안쪽 줄은 inBlock(키로 읽지 않는다) */
function shapes(lines: string[]): Shape[] {
  const out: Shape[] = []
  let blockCol = -1
  for (const line of lines) {
    const sh = shapeOf(line)
    let ind = 0
    while (line[ind] === ' ') ind++
    if (blockCol >= 0 && (sh.blank || ind > blockCol)) { out.push({ ...sh, inBlock: true }); continue }
    blockCol = -1
    out.push({ ...sh, inBlock: false })
    if (sh.block) blockCol = sh.dashes.length ? sh.dashes[0] : sh.keyCol
  }
  return out
}

/** 줄 L 의 키 열 col 이 속한 묶음의 경로(뿌리에서) — 바이너리처럼 줄의 들여쓰기로 읽는다 */
function parentPath(sh: Shape[], L: number, keyCol: number, dashes: number[]): string[] {
  const segs: string[] = []
  let col = keyCol
  if (dashes.length) { for (let k = dashes.length - 1; k >= 0; k--) segs.push('[]'); col = dashes[0] }
  for (let j = L - 1; j >= 0 && col > 0; j--) {
    const s = sh[j]
    if (s.blank || s.inBlock) continue
    if (s.key !== null && s.keyCol === col && s.dashes.length && s.dashes[0] < col) {
      for (let k = s.dashes.length - 1; k >= 0; k--) segs.push('[]')
      col = s.dashes[0]
      continue
    }
    const start = s.dashes.length ? s.dashes[0] : s.keyCol
    if (start >= col) continue
    if (s.key !== null && s.keyCol < col) {
      segs.push(s.key)
      if (s.dashes.length) { for (let k = s.dashes.length - 1; k >= 0; k--) segs.push('[]'); col = s.dashes[0] } else col = s.keyCol
      continue
    }
    if (s.key === null && s.dashes.length && s.dashes[s.dashes.length - 1] < col) {
      for (let k = s.dashes.length - 1; k >= 0; k--) segs.push('[]')
      col = s.dashes[0]
      continue
    }
    break
  }
  return segs.reverse()
}

/** 같은 묶음에 이미 있는 키 */
function siblings(sh: Shape[], L: number, keyCol: number, itemStart: boolean): string[] {
  const out: string[] = []
  if (!itemStart) {
    for (let j = L - 1; j >= 0; j--) {
      const s = sh[j]
      if (s.blank || s.inBlock) continue
      if (s.key !== null && s.keyCol === keyCol) { out.push(s.key); if (s.dashes.length) break; continue }
      const start = s.dashes.length ? s.dashes[0] : s.keyCol
      if (start < keyCol) break
    }
  }
  for (let j = L + 1; j < sh.length; j++) {
    const s = sh[j]
    if (s.blank || s.inBlock) continue
    if (s.dashes.length && s.dashes[0] < keyCol) break
    const start = s.dashes.length ? s.dashes[0] : s.keyCol
    if (start < keyCol) break
    if (s.key !== null && s.keyCol === keyCol && !s.dashes.length) out.push(s.key)
  }
  return out
}

export interface Candidate {
  label: string
  /** 넣을 글 */
  insert: string
  detail?: string
  info?: string
  kind: 'key' | 'value'
  /** 넣은 뒤 값 고르기를 다시 연다 */
  reopen?: boolean
  boost?: number
}

export interface CompletionResult { from: number; candidates: Candidate[] }

function keyInfo(d: KeyDef | undefined): string {
  if (!d) return ''
  const bits = [d.desc]
  if (d.default !== undefined && d.default !== null && d.default !== '') bits.push(`기본값: ${String(d.default)}`)
  if (d.values?.length) bits.push(`허용값: ${d.values.join(' · ')}`)
  return bits.filter(Boolean).join('\n')
}

function hasValueChoices(d: KeyDef | undefined, ctx: EditorCtx): boolean {
  if (!d) return false
  return !!d.values?.length || d.types.includes('boolean') || (offersFiles(d) && !!ctx.files?.length)
    || (d.pid && !!ctx.parts?.length)
}

function valueCandidates(d: KeyDef | undefined, ctx: EditorCtx, pidOnly = false): Candidate[] {
  if (!d) return []
  const out: Candidate[] = []
  const seen = new Set<string>()
  const add = (c: Candidate) => { if (!seen.has(c.label)) { seen.add(c.label); out.push(c) } }
  if (d.pid) for (const p of ctx.parts ?? []) add({ label: String(p.pid), insert: String(p.pid), detail: p.title || '(제목 없음)', info: `파트 ${p.pid} — ${p.file}`, kind: 'value' })
  if (pidOnly) return out
  for (const v of d.values ?? []) add({ label: v, insert: v, detail: '허용값', kind: 'value', boost: 1 })
  if (d.types.includes('boolean')) for (const b of ['true', 'false']) add({ label: b, insert: b, detail: '참거짓', kind: 'value' })
  if (offersFiles(d)) for (const f of ctx.files ?? []) add({ label: f, insert: f, detail: '세션 파일', kind: 'value', boost: 2 })
  if (d.default !== undefined && d.default !== null && d.default !== '') {
    const s = String(d.default)
    add({ label: s, insert: s, detail: '기본값', kind: 'value' })
  }
  return out
}

/** 커서 자리에서 고를 것 — 키 자리면 그 묶음의 (아직 안 쓴) 키, 값 자리면 허용값 · 참거짓 · 세션 파일 · 덱의 파트 · 기본값 */
export function completeAt(text: string, pos: number, doc: Pick<DocSpec, 'root'>, ctx: EditorCtx = {}): CompletionResult | null {
  const before = text.slice(0, pos)
  const L = (before.match(/\n/g) ?? []).length
  const lineStart = before.lastIndexOf('\n') + 1
  const lines = text.split('\n')
  const sh = shapes(lines)
  if (sh[L]?.inBlock) return null
  const cur = text.slice(lineStart, pos)
  const s = shapeOf(cur)
  if (cur.slice(s.keyCol).startsWith('#')) return null
  // 값 자리 — 「키:」 뒤
  if (s.key !== null && s.afterColon >= 0 && s.afterColon <= cur.length) {
    const val = cur.slice(s.afterColon)
    if (/^\s*[|>]/.test(val) || /^\s*["']/.test(val)) return null
    const path = [...parentPath(sh, L, s.keyCol, s.dashes), s.key]
    const node = resolve(doc.root, path)
    const inFlow = val.lastIndexOf('[') > val.lastIndexOf(']')
    const prefix = /[^\s,[\]{}]*$/.exec(val)![0]
    const def = inFlow ? node?.item?.def ?? (node?.def?.pid ? node.def : undefined) : node?.def
    const cands = valueCandidates(def, ctx, inFlow && !node?.item?.def)
    return cands.length ? { from: pos - prefix.length, candidates: cands } : null
  }
  // 키 자리(또는 스칼라 목록의 항목)
  const typed = cur.slice(s.keyCol)
  if (!/^[\w.-]*$/.test(typed)) return null
  const keyCol = s.blank ? cur.length - typed.length : s.keyCol
  const parent = parentPath(sh, L, keyCol, s.dashes)
  const node = resolve(doc.root, parent)
  if (s.dashes.length && !node?.children.size) {
    // 스칼라 목록의 항목(- 뒤) — 항목의 정의, 없으면 목록이 파트 번호 목록이면 파트
    const listNode = resolve(doc.root, parent.slice(0, -1))
    const d = node?.def ?? (listNode?.def?.pid ? listNode.def : undefined)
    const cands = valueCandidates(d, ctx, !node?.def)
    return cands.length ? { from: pos - typed.length, candidates: cands } : null
  }
  if (!node || !node.children.size) return null
  const used = new Set(siblings(sh, L, keyCol, s.dashes.length > 0))
  const pad = ' '.repeat(keyCol)
  const cands: Candidate[] = []
  for (const [name, child] of node.children) {
    if (used.has(name)) continue
    const d = child.def
    let insert = `${name}: `
    let reopen = hasValueChoices(d, ctx)
    if (child.item?.children.size) { insert = `${name}:\n${pad}  - `; reopen = false }
    else if (child.children.size && !(d?.types.includes('array'))) { insert = `${name}:\n${pad}  `; reopen = false }
    cands.push({
      label: name, insert, kind: 'key', reopen, boost: d?.required ? 2 : 0,
      detail: `${d?.rawType ?? (child.children.size ? 'object' : '')}${d?.required ? ' · 필수' : ''}`, info: keyInfo(d),
    })
  }
  return { from: pos - typed.length, candidates: cands }
}
