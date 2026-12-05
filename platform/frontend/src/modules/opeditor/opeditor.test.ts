// op 편집기 시험 — 키 표 나무 · 값 꼴 · 모르는 키(바이너리 D12 와 같은 셈) · 고르기 자리 · 카탈로그 예제 65 를 편집기에 불러 오류 0(경고는 표로)
import { describe, expect, it } from 'vitest'
import catalogData from '@opeditor-catalog'
import type { OperationDetail, OperationKey } from '@/shared/api/types'
import {
  argsFromEditor, buildKeyTree, checkValue, closestKey, dumpDoc, editorValuesFromArgs, fieldWarnings, loadDoc, opModel, parseType, resolve,
  splitPath, unsafeValues, type KeyDef,
} from './schema'
import { completeAt, lintDoc } from './yamlLint'

const OPS: OperationDetail[] = catalogData.operations
const k = (path: string, type: string, extra: Partial<OperationKey> = {}): OperationKey => ({ path, type, required: false, desc: '', ...extra })
const def = (types: string, extra: Partial<KeyDef> = {}): KeyDef => ({
  path: 'x', rawType: types, types: parseType(types).types, required: false, desc: '', pid: false, output: false, ...extra,
})

describe('키 표 나무', () => {
  it('경로 조각 · 목록 자체와 항목의 정의 · 꼴 이름 고쳐 읽기', () => {
    expect(splitPath('contacts[].slave.pid')).toEqual(['contacts', '[]', 'slave', 'pid'])
    expect(splitPath('loads[].curve[]')).toEqual(['loads', '[]', 'curve', '[]'])
    const { root, notes } = buildKeyTree([
      k('contacts[]', 'array'), k('contacts[].action', 'enum', { values: ['create', 'detect'] }),
      k('loads[].curve', 'array'), k('loads[].curve[]', 'array'),
      k('pid_start', 'int', { default: 0 }), k('part', 'string|integer'), k('weird', 'tensor'),
    ])
    expect(resolve(root, ['contacts'])?.def?.types).toEqual(['array'])            // 'contacts[]' 은 목록 자체(따로 정의가 없다)
    expect([...resolve(root, ['contacts', '[]'])!.children.keys()]).toEqual(['action'])
    expect(resolve(root, ['loads', '[]', 'curve', '[]'])?.def?.types).toEqual(['array'])   // 'curve' 가 따로 있으면 'curve[]' 는 항목
    expect(resolve(root, ['pid_start'])?.def?.types).toEqual(['integer'])
    expect(resolve(root, ['part'])?.def).toMatchObject({ types: ['string', 'integer'], pid: true })
    expect(resolve(root, ['weird'])?.def?.types).toEqual([])                   // 모르는 꼴은 재지 않는다
    expect(notes.map((n) => n.path)).toEqual(['pid_start', 'weird'])         // 조용히 버리지 않고 남긴다
  })
  it('설정 인자는 키 표 전체, 목록 인자는 그 yaml_path 자리, 나머지는 칸 — 자리 인자 op 의 키 표(다른 YAML 꼴)는 쓰지 않는다', () => {
    const byName = Object.fromEntries(OPS.map((o) => [o.name, o]))
    const matdb = opModel(byName.matdb)
    expect(matdb.docs.map((d) => [d.param.name, d.kind])).toEqual([['materials', 'array']])
    expect([...matdb.docs[0].root.item!.children.keys()]).toContain('match')
    expect(matdb.fields.find((f) => f.param.name === 'damping_preset')?.def.values).toContain('smartphone_drop')   // 키 표의 values 로 고르기
    expect(opModel(byName.contact).docs[0].root.children.has('contacts')).toBe(true)
    expect(opModel(byName.map).docs).toEqual([])
    expect(opModel(byName.squeeze).docs.map((d) => d.param.name)).toEqual(['config'])
    expect(opModel(byName['cleanup-nodes']).fields.find((f) => f.param.name === 'mode')).toMatchObject({ strict: false, def: { values: ['report', 'safe', 'force'] } })
    expect(opModel(byName.postprocess).fields.find((f) => f.param.name === 'job_key')).toMatchObject({ strict: true, def: { pattern: '^stcx:[0-9]+$' } })
  })
})

describe('값 꼴 · 모르는 키', () => {
  it('정수 · 수 · 참거짓 · 허용값 · pattern · 세션 파일 · 제어 문자', () => {
    expect(checkValue(def('integer'), 2)).toEqual([])
    expect(checkValue(def('integer'), 1.5)[0]).toMatch(/^꼴이 다릅니다 — 정수 칸에 수 1.5/)
    expect(checkValue(def('number'), 2)).toEqual([])                         // 수 칸은 정수도 받는다
    expect(checkValue(def('number'), 0.25)).toEqual([])
    expect(checkValue(def('number'), '1e-3')[0]).toMatch(/^꼴이 다릅니다/)
    expect(checkValue(def('boolean'), 'yes')[0]).toMatch(/참거짓/)
    expect(checkValue(def('string'), 12)).toEqual([])                         // 글 칸 — 바이너리가 글로 읽는다
    expect(checkValue(def('string|integer'), [1])[0]).toMatch(/글 또는 정수 칸에 목록/)
    expect(checkValue(def('enum', { values: ['xy', 'yz', 'zx'] }), 'xz')[0]).toBe('허용값 밖 「xz」 — xy · yz · zx')
    expect(checkValue(def('integer', { values: ['1', '2'] }), 2)).toEqual([])
    expect(checkValue(def('string', { pattern: '^stcx:[0-9]+$' }), 'stcx-1')[0]).toMatch(/꼴이 맞지 않습니다/)
    expect(checkValue(def('file'), 'a.k', { files: ['b.k'] })[0]).toMatch(/세션에 없는 파일 「a.k」/)
    expect(checkValue(def('file', { output: true }), 'new.k', { files: ['b.k'] })).toEqual([])   // 출력 이름은 세션에 없어도 된다
    expect(checkValue(def('file'), 'a.k')).toEqual([])                        // 세션을 모르면 견주지 않는다
    expect(checkValue({ ...def('string'), path: 'model' }, 'C:\temp\new.k')[0]).toMatch(/제어 문자/)
    expect(checkValue({ ...def('string'), path: 'material_card' }, '*MAT\n1 2')).toEqual([])   // 카드 글은 여러 줄이 맞다
    expect(checkValue(def('integer'), null)).toEqual(['값이 비었습니다'])
    expect(checkValue(def('object'), null)).toEqual([])
  })
  it('비슷한 키는 바이너리 D12 와 같은 셈(대소문자 무시 · 이웃 바꿈 1 · 길이별 한도)', () => {
    expect(closestKey('outptu', ['model', 'output'])).toBe('output')
    expect(closestKey('frction', ['friction', 'fraction_x'])).toBe('friction')
    expect(closestKey('sorce', ['source', 'scale'])).toBe('source')
    expect(closestKey('Model', ['model'])).toBe('model')
    expect(closestKey('pd', ['pid', 'pids'])).toBe('pid')                     // 길이 4 이하는 한 글자
    expect(closestKey('zzzzzz', ['model', 'output'])).toBe('')
  })
})

const CONTACT = opModel(OPS.find((o) => o.name === 'contact')!).docs[0]

describe('YAML 진단 — 자리가 붙은 경고 · 오류', () => {
  it('모르는 키 · 항목 안 · 꼴 · 허용값은 경고, 읽히지 않는 글 · 묶음 아닌 설정은 오류', () => {
    const text = 'model: a.k\noutptu: b.k\ncontacts:\n  - action: crate\n    frction: 0.2\n    friction: yes\n'
    const ds = lintDoc(text, CONTACT, { files: ['a.k'] })
    expect(ds.map((d) => [d.severity, d.line, d.message])).toEqual([
      ['warning', 2, '모르는 키 outptu (비슷한 키: output)'],
      ['warning', 4, expect.stringMatching(/^허용값 밖 「crate」/)],
      ['warning', 5, '모르는 키 frction (비슷한 키: friction)'],
      ['warning', 6, expect.stringMatching(/^꼴이 다릅니다 — 수 칸에 글 「yes」/)],
    ])
    expect(text.slice(ds[0].from, ds[0].to)).toBe('outptu')
    expect(lintDoc('model: a.k\n  bad: [\n', CONTACT)[0]).toMatchObject({ severity: 'error', message: expect.stringMatching(/^YAML 을 읽지 못했습니다/) })
    expect(lintDoc('- a\n- b\n', CONTACT)[0]).toMatchObject({ severity: 'error', message: '설정은 「키: 값」 묶음이어야 합니다' })
    expect(lintDoc('model: a.k\nmodel: b.k\n', CONTACT)[0].severity).toBe('error')       // 같은 키 둘 — 보낼 JSON 이 하나를 잃는다
    expect(lintDoc('   \n', CONTACT)).toEqual([])
  })

  it('인자(JSON)로 옮기면 값이 바뀌는 YAML 은 오류 — .inf · .nan · 2^53 넘는 정수 · 병합 키 「<<」(조용히 바꾸지 않는다 · 검토 12-04)', () => {
    const text = 'base: &b {friction: 0.2, pid: 3}\ncontacts:\n  - <<: *b\n    pid: 4\ntol: .inf\nn: .nan\nbig: 12345678901234567890\n'
      + 'ok_float: 1e20\nok_int: 9007199254740991\nok_hex: 0x1F\nquoted: "12345678901234567890"\n'
    const u = unsafeValues(text)
    expect(u.map((x) => [x.line, text.slice(x.from, x.to)])).toEqual([[3, '<<'], [5, '.inf'], [6, '.nan'], [7, '12345678901234567890']])
    expect(u[0].message).toMatch(/^병합 키 「<<」 는 쓸 수 없습니다/)
    expect(u[3].message).toMatch(/2\^53 을 넘어/)
    // 편집기 진단도 오류 · 보내지 않는다(argsFromEditor) — 읽기만 하면 .inf 는 null, 큰 정수는 깎인 수, << 는 글자 키였다
    expect(lintDoc(text, CONTACT).filter((d) => d.severity === 'error').map((d) => d.line)).toEqual([3, 5, 6, 7])
    expect(loadDoc('tol: .inf\n')).toEqual({ tol: Infinity })
    const sent = argsFromEditor(opModel(OPS.find((o) => o.name === 'contact')!), { fields: {}, docs: { [CONTACT.param.name]: 'tol: .nan\n' } })
    expect(sent.args).toEqual({})
    expect(sent.errors[0]).toMatchObject({ param: CONTACT.param.name, line: 1, message: expect.stringMatching(/null 이 됩니다/) })
    expect(unsafeValues('a: [1, 2\n')).toEqual([])                       // 읽히지 않는 글은 읽기 오류가 말한다
  })
  it('세션에 없는 파일 · 열린 묶음(아래 키를 적지 않은 자리)은 모르는 키를 말하지 않는다', () => {
    const cclip = opModel(OPS.find((o) => o.name === 'cclip')!).docs.find((d) => d.param.name === 'clips')!
    expect(lintDoc('- pid: 3\n  material:\n    E: 1\n    anything: 2\n', cclip)).toEqual([])
    expect(lintDoc('- pid: 3\n  wdth: 2\n', cclip)[0].message).toBe('모르는 키 wdth (비슷한 키: width)')
    const tet = opModel(OPS.find((o) => o.name === 'tetremesh')!).docs[0]        // model 이 file 꼴인 키 표
    expect(lintDoc('model: x.k\n', tet, { files: ['a.k'] })[0].message).toMatch(/세션에 없는 파일 「x.k」/)
    expect(lintDoc('model: x.k\n', CONTACT, { files: ['a.k'] })).toEqual([])      // contact 의 model 은 string 꼴 — 경고는 키 표대로
  })
})

describe('고르기 자리', () => {
  const ctx = { files: ['deck.k', 'other.k'], parts: [{ pid: 7, title: 'PCB', file: 'deck.k' }, { pid: 9, title: 'Frame', file: 'deck.k' }] }
  const labels = (text: string, doc = CONTACT) => completeAt(text, text.length, doc, ctx)?.candidates.map((c) => c.label) ?? null
  it('키 자리 — 맨 위 · 항목 안 · 아래 묶음, 이미 쓴 키는 빼고 필수를 앞에', () => {
    expect(labels('model: a.k\n')).toEqual(expect.arrayContaining(['output', 'contacts']))
    expect(labels('model: a.k\n')).not.toContain('model')
    const item = labels('contacts:\n  - action: create\n    ')!
    expect(item).toEqual(expect.arrayContaining(['slave', 'master', 'friction']))
    expect(item).not.toContain('action')
    expect(labels('contacts:\n  - ')).toContain('action')
    expect(labels('contacts:\n  - action: create\n    slave:\n      ')).toEqual(expect.arrayContaining(['pid', 'pids']))
    expect(labels('contacts:\n  - action: create\n    slave:\n      pid: 1\n    fr')).toContain('friction')   // 앞 묶음에서 나왔다
    const t = 'contacts:\n  - action: create\n    sla'
    const r = completeAt(t, t.length, CONTACT, ctx)!
    expect(r.from).toBe(t.length - 3)
    expect(r.candidates.find((c) => c.label === 'slave')?.insert).toBe('slave:\n      ')
    expect(completeAt('', 0, CONTACT, ctx)!.candidates.find((c) => c.label === 'contacts')?.insert).toBe('contacts:\n  - ')
  })
  it('값 자리 — 허용값 · 참거짓 · 세션 파일 · 덱의 파트(흐름 목록 안도) · 블록 글과 주석은 없다', () => {
    expect(labels('contacts:\n  - action: ')).toEqual(expect.arrayContaining(['create', 'detect', 'analyze']))
    expect(labels('model: ')).toEqual(['deck.k', 'other.k'])                    // contact 의 model 은 string 꼴이지만 입력 파일 이름이다
    expect(labels('contacts:\n  - action: create\n    slave:\n      pid: ')).toEqual(['7', '9', '0'])   // 덱의 파트, 끝에 기본값
    expect(labels('contacts:\n  - action: create\n    slave:\n      pids: [7, ')).toEqual(['7', '9'])
    expect(labels('contacts:\n  - action: create\n    slave:\n      pids:\n        - ')).toEqual(['7', '9'])
    expect(labels('contacts:\n  - action: detect\n    auto_create: ')).toEqual(expect.arrayContaining(['true', 'false']))
    expect(labels('title: |\n  ')).toBeNull()
    expect(labels('# mo')).toBeNull()
  })
})

describe('인자 ↔ 편집기', () => {
  const matdb = opModel(OPS.find((o) => o.name === 'matdb')!)
  it('편집기 글은 플랫폼 설정 꼴 — 묶음은 블록 · 스칼라 목록은 한 줄 · 묶음 목록은 들여 쓴 - · 여러 줄 글은 블록 글', () => {
    const v = { model: 'a.k', boundaries: [{ part: 9, direction: [0, 0, -1], slave: { pid: 1 } }], curve: [[0, 1], [2, 3]],
      card: '*MAT_ELASTIC\n         1  7.85E-09\n', on: 'yes', empty: [] }
    const text = dumpDoc(v)
    expect(text).toBe('model: a.k\nboundaries:\n  - part: 9\n    direction: [0, 0, -1]\n    slave:\n      pid: 1\ncurve:\n  - [0, 1]\n  - [2, 3]\n'
      + 'card: |\n  *MAT_ELASTIC\n           1  7.85E-09\n\'on\': \'yes\'\nempty: []\n')
    expect(loadDoc(text)).toEqual(v)
  })
  it('빈 문서는 인자를 빼고, 읽히지 않는 문서는 오류 · 칸은 그대로', () => {
    expect(argsFromEditor(matdb, { fields: { model: 'a.k', output: 'o.k' }, docs: { materials: '  \n' } })).toEqual({ args: { model: 'a.k', output: 'o.k' }, errors: [] })
    const bad = argsFromEditor(matdb, { fields: {}, docs: { materials: '- match: [\n' } })
    expect(bad.errors[0]).toMatchObject({ param: 'materials', message: expect.stringMatching(/^YAML 을 읽지 못했습니다/) })
    expect(argsFromEditor(matdb, { fields: {}, docs: { materials: '- match: 2026-12-04\n' } }).args).toEqual({ materials: [{ match: '2026-12-04' }] })
  })
  it('칸 경고 — 빈 칸은 말하지 않고(서버 검사가 필수를 말한다) 꼴 · 허용값만', () => {
    expect(fieldWarnings(matdb, {})).toEqual([])
    expect(fieldWarnings(matdb, { damping_preset: 'phone' })[0]).toMatchObject({ param: 'damping_preset', message: expect.stringMatching(/^허용값 밖/) })
    expect(fieldWarnings(matdb, { model: 'x.k' }, { files: ['a.k'] })[0].message).toMatch(/세션에 없는 파일/)
  })
})

/** 예제 하나를 편집기에 불러(칸 값 · 문서 글) 견준다 → 오류 · 경고 줄 */
function loadExample(op: OperationDetail) {
  const model = opModel(op)
  const v = editorValuesFromArgs(model, op.example.args)
  const back = argsFromEditor(model, v)
  const errors: string[] = back.errors.map((e) => `${op.name} ${e.param}: ${e.message}`)
  const warnings: string[] = fieldWarnings(model, v.fields).map((w) => `${op.name} ${w.param}: ${w.message}`)
  for (const d of model.docs) {
    for (const g of lintDoc(v.docs[d.param.name] ?? '', d)) {
      ;(g.severity === 'error' ? errors : warnings).push(`${op.name} ${d.param.name}:${g.line} ${g.message}`)
    }
  }
  return { back, errors, warnings }
}

// 예제에서 나는 경고(platform/core 카탈로그 · 2026-12-04) — 모두 「키 표가 모자란」 자리다(편집기는 표대로 말한다 · 바이너리 D12 는 받는다).
// 낱 op(bend · indent · warpage · offset · elform · disconnect · restack · iga)의 예제는 assemble 꼴(base_model · output · material ·
// operations[])로 적혔는데, 그 op 의 키 표는 낱 꼴(type · target_pid …)만 적었다 — 바이너리는 공통 머리(standalone_ops.cpp standaloneKeys)로
// 받는다. refine 의 ratio 는 표에 맨 위로만 있고 operations[] 항목 안에는 없다. 표를 고치면 이 목록을 줄인다(고치지 않고 보고 — 맥락 8절).
const EXPECTED_WARNINGS = [
  'bend config:1 모르는 키 base_model', 'bend config:2 모르는 키 output', 'bend config:3 모르는 키 material',
  'bend config:6 모르는 키 dynain_embed', 'bend config:7 모르는 키 operations',
  'indent config:1 모르는 키 base_model', 'indent config:2 모르는 키 output',
  'warpage config:1 모르는 키 base_model', 'warpage config:2 모르는 키 output', 'warpage config:3 모르는 키 operations',
  'offset config:1 모르는 키 base_model', 'offset config:2 모르는 키 output', 'offset config:3 모르는 키 operations',
  'refine config:5 모르는 키 ratio',
  'elform config:1 모르는 키 base_model', 'elform config:2 모르는 키 output', 'elform config:3 모르는 키 operations',
  'disconnect config:1 모르는 키 base_model', 'disconnect config:2 모르는 키 output', 'disconnect config:3 모르는 키 operations',
  'iga config:3 모르는 키 operations',
  'restack config:1 모르는 키 base_model', 'restack config:2 모르는 키 output', 'restack config:3 모르는 키 operations',
]

describe('카탈로그 예제를 편집기에 불러(관문)', () => {
  it(`예제 ${OPS.length} 개 — 오류 0 · 인자가 그대로 돌아온다 · 경고는 표 그대로`, () => {
    const errors: string[] = []
    const warnings: string[] = []
    for (const op of OPS) {
      const r = loadExample(op)
      errors.push(...r.errors)
      warnings.push(...r.warnings)
      expect(r.back.args, op.name).toEqual(op.example.args)
    }
    expect(errors).toEqual([])
    if (__OPEDITOR_CATALOG_OVERRIDE__) {
      // 다른 판의 카탈로그(KOORM_CATALOG_JSON) — 오류 0 만 재고 경고 표는 찍는다
      // eslint-disable-next-line no-console
      console.log(`예제 ${OPS.length} · 오류 ${errors.length} · 경고 ${warnings.length}\n${warnings.join('\n')}`)
    } else {
      expect(OPS.length).toBe(65)
      expect(warnings).toEqual(EXPECTED_WARNINGS)
    }
  })
})
