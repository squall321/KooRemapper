// 섞인 말투를 잡는 시험 — 콘솔 화면 글(따옴표 · 템플릿 · JSX 글 안 한글)은 모두 합쇼체 — 설명은 「~습니다」, 사용자가 할 일은 「~십시오 · ~지 마십시오」. 해라체 · 해요체 끝맺음이 있으면 빨강(사용자 결정 12-04 「모두 합쇼체 · 콘솔 전체」 · 「지시는 -십시오, 설명은 -ㅂ니다」), 사용자가 할 일을 「~ㅂ니다」 로 쓴 서술 꼴 지시도 빨강(사용자 결정 12-05 「둘 다 맞춘다」)
import ts from 'typescript'
import { describe, expect, it } from 'vitest'
import guideJson from '../../mcp_server/guide.json'
import toneRules from './tone.rules.json'

// 콘솔 소스 — 시험 · 성질 검사 · 형 선언은 화면 글이 아니다
const SOURCES = import.meta.glob(['./**/*.{ts,tsx}', '!./**/*.test.{ts,tsx}', '!./**/*.check.ts', '!./**/*.d.ts'],
  { query: '?raw', import: 'default', eager: true }) as Record<string, string>

// 규칙(끝맺음 정규식 · 거를 목록 · 표본 표)은 tone.rules.json 한 벌이다 — 정규식의 `{END}` 는 끝맺음 자리(end)로 바꿔 끼운다
const RULES: { kind: string; re: RegExp }[] = toneRules.rules.map((r) => ({ kind: r.kind, re: new RegExp(r.re.replace('{END}', toneRules.end), 'g') }))
export const NOT_AN_ENDING: { re: RegExp; why: string }[] = toneRules.not_an_ending.map((n) => ({ re: new RegExp(n.re), why: n.why }))

/** 글 하나의 해라체 · 해요체 끝맺음 — 거를 목록에 걸린 낱말은 뺀다 */
export function toneProblems(text: string): { kind: string; word: string }[] {
  if (!/[가-힣]/.test(text)) return []
  const out: { kind: string; word: string }[] = []
  for (const r of RULES) {
    for (const m of text.matchAll(r.re)) {
      if (!NOT_AN_ENDING.some((n) => n.re.test(m[0]))) out.push({ kind: r.kind, word: m[0] })
    }
  }
  return out
}

// 서술 꼴 지시 막기 — 재는 법과 눈먼 자리는 tone.rules.json 의 _comment_instruction. 구절(allow · was)의 빈칸은 줄바꿈을 건너 맞춘다(JSX 글은 줄이 꺾인다)
const INSTR = toneRules.instruction
const phrase = (s: string, flags = '') => new RegExp(s.split(' ').map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+'), flags)
const INSTR_VERB = new RegExp(INSTR.re.replace('{VERBS}', INSTR.verbs.join('|')).replace('{END}', toneRules.end), 'g')
const INSTR_ALLOW = INSTR.allow.map((a) => phrase(a.has, 'g'))
const INSTR_WAS = INSTR.was.map((w) => ({ was: w, re: phrase(w) }))

/** 글 하나의 서술 꼴 지시 — 손 동사가 「-ㅂ니다」 로 끝맺음 자리에 선 낱말(글 차례) · 되돌림 금지 표의 옛 마디(표 차례). allow 구절은 가리고 잰다 */
export function instructionProblems(text: string): string[] {
  let t = text
  for (const a of INSTR_ALLOW) t = t.replace(a, '_')
  return [...[...t.matchAll(INSTR_VERB)].map((m) => m[0]), ...INSTR_WAS.filter((w) => w.re.test(t)).map((w) => w.was)]
}

/** 소스 하나의 화면 글 — 따옴표 · 템플릿 조각 · JSX 글(주석 · 코드는 빼고). 자리는 줄 번호 */
export function screenTexts(name: string, src: string): { line: number; text: string }[] {
  const sf = ts.createSourceFile(name, src, ts.ScriptTarget.Latest, true, name.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS)
  const out: { line: number; text: string }[] = []
  const at = (n: ts.Node) => sf.getLineAndCharacterOfPosition(n.getStart()).line + 1
  const visit = (n: ts.Node) => {
    if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n) || ts.isJsxText(n)) out.push({ line: at(n), text: n.text })
    else if (ts.isTemplateExpression(n)) {
      out.push({ line: at(n), text: n.head.text })
      for (const s of n.templateSpans) out.push({ line: at(s), text: s.literal.text })
    }
    ts.forEachChild(n, visit)
  }
  visit(sf)
  return out
}

/** 길잡이 표의 글 — MCP get_guide 와 콘솔 길잡이(GET /system/guide)가 함께 낸다. `_` 로 시작하는 칸은 주석이라 건너뛴다. 자리는 칸 경로 */
function guideTexts(): { at: string; text: string }[] {
  const out: { at: string; text: string }[] = []
  const walk = (v: unknown, at: string) => {
    if (typeof v === 'string') out.push({ at, text: v })
    else if (Array.isArray(v)) v.forEach((x, i) => walk(x, `${at}[${i}]`))
    else if (v && typeof v === 'object') for (const [k, x] of Object.entries(v)) if (!k.startsWith('_')) walk(x, `${at}.${k}`)
  }
  walk(guideJson, 'guide')
  return out
}

describe('말투 — 콘솔 화면 글은 모두 합쇼체(설명 -ㅂ니다 · 지시 -십시오)', () => {
  it('규칙이 끝맺음을 가른다', () => {
    expect(RULES.length).toBe(4)                                    // 규칙 파일이 비어 초록이 되지 않게
    expect(toneRules.samples.length).toBeGreaterThan(15)
    for (const s of toneRules.samples) {
      expect(toneProblems(s.text).map((p) => [p.kind, p.word]), s.text).toEqual(s.problems)
    }
  })

  it('JSX 글 · 템플릿 조각 · 따옴표를 모두 읽고 주석은 읽지 않는다', () => {
    const src = "// 주석은 없다\nexport const a = (x: number) => <div title=\"제목이다\">{x} 개를 옮겼다 {`${x} 줄이 남는다`}</div>\n"
    expect(screenTexts('t.tsx', src).flatMap((t) => toneProblems(t.text)).map((p) => p.word)).toEqual(['제목이다', '옮겼다', '남는다'])
  })

  // 길잡이 표의 글(사용자 결정 12-04 「guide.json 합쇼체로」)
  it('길잡이 표(platform/mcp_server/guide.json)의 글도 합쇼체다', () => {
    const texts = guideTexts()
    expect(texts.filter((t) => /[가-힣]/.test(t.text)).length).toBeGreaterThan(10)   // 자리가 깨져 0 개를 읽고 초록이 되지 않게
    const bad = texts.flatMap((t) => toneProblems(t.text).map((p) => `${t.at} ${p.kind} 「${p.word}」 — ${t.text.slice(0, 80)}`))
    expect(bad, `guide.json 을 합쇼체로 고친다\n${bad.join('\n')}`).toEqual([])
  })

  it(`콘솔 소스 ${Object.keys(SOURCES).length}개에 해라체 · 해요체 끝맺음이 없다`, () => {
    expect(Object.keys(SOURCES).length).toBeGreaterThan(100)        // 읽는 자리가 깨지면 0 개를 읽고 초록이 된다
    const bad: string[] = []
    for (const [file, src] of Object.entries(SOURCES)) {
      for (const t of screenTexts(file, src)) {
        for (const p of toneProblems(t.text)) bad.push(`${file.replace(/^\.\//, 'src/')}:${t.line} ${p.kind} 「${p.word}」 — ${t.text.replace(/\s+/g, ' ').trim().slice(0, 80)}`)
      }
    }
    expect(bad, `합쇼체로 고친다(「~습니다」 · 인용이면 거를 목록에 이유와 함께)\n${bad.join('\n')}`).toEqual([])
  })

  it('서술 꼴 지시를 가른다', () => {
    expect(INSTR.verbs.length).toBe(15)                             // 표가 조용히 줄어 초록이 되지 않게 — 빼려면 이 수도 고친다
    expect(INSTR.was.length).toBe(71)
    expect(INSTR.samples.length).toBeGreaterThan(15)
    for (const a of INSTR.allow) {
      expect(a.has, 'allow 는 구절로 적는다(낱말 하나면 그 동사를 통째로 봐주게 된다)').toMatch(/\S \S/)
      expect(a.why.length, a.has).toBeGreaterThan(5)
    }
    for (const s of INSTR.samples) expect(instructionProblems(s.text), s.text).toEqual(s.problems)
  })

  it('콘솔 화면 글 · 길잡이 표에 서술 꼴 지시가 없다', () => {
    const bad: string[] = []
    for (const [file, src] of Object.entries(SOURCES)) {
      for (const t of screenTexts(file, src)) {
        for (const p of instructionProblems(t.text)) bad.push(`${file.replace(/^\.\//, 'src/')}:${t.line} 「${p}」 — ${t.text.replace(/\s+/g, ' ').trim().slice(0, 80)}`)
      }
    }
    for (const t of guideTexts()) for (const p of instructionProblems(t.text)) bad.push(`${t.at} 「${p}」 — ${t.text.slice(0, 80)}`)
    expect(bad, `사용자가 할 일이면 「-십시오」 로 고친다(설명이면 tone.rules.json 의 instruction.allow 에 구절과 까닭을 적는다)\n${bad.join('\n')}`).toEqual([])
  })
})
