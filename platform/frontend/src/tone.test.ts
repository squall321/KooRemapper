// 섞인 말투를 잡는 시험 — 콘솔 화면 글(따옴표 · 템플릿 · JSX 글 안 한글)은 모두 합쇼체 — 설명은 「~습니다」, 사용자가 할 일은 「~십시오 · ~지 마십시오」. 해라체 · 해요체 끝맺음이 있으면 빨강(사용자 결정 12-04 「모두 합쇼체 · 콘솔 전체」 · 「지시는 -십시오, 설명은 -ㅂ니다」)
import ts from 'typescript'
import { describe, expect, it } from 'vitest'
import guideJson from '../../mcp_server/guide.json'

// 콘솔 소스 — 시험 · 성질 검사 · 형 선언은 화면 글이 아니다
const SOURCES = import.meta.glob(['./**/*.{ts,tsx}', '!./**/*.test.{ts,tsx}', '!./**/*.check.ts', '!./**/*.d.ts'],
  { query: '?raw', import: 'default', eager: true }) as Record<string, string>


// 끝맺음 자리 — 글 끝 · 문장 부호 · 괄호 · 줄표 · 낫표 닫기, 또는 빈칸 뒤 줄표 · 가운뎃점 · 여는 괄호 · 화살표 · 줄바꿈
const END = String.raw`(?=$|[.!?…,;:()\]」』"'\`—–]|\s*$|\s+[—–\-·(「\[{→]|\s*\n)`
const RULES: { kind: '해라체' | '해요체'; re: RegExp }[] = [
  { kind: '해라체', re: new RegExp(String.raw`[가-힣]*[가-힣]다` + END, 'g') },                       // 없다 · 한다 · 했다 · 이다 (합쇼체 -니다 는 뺀다)
  { kind: '해라체', re: new RegExp(String.raw`[가-힣]*(?:나|가|까|니|냐)\?`, 'g') },                    // 켜졌나? · 할까? (합쇼체 -니까? 는 뺀다)
  { kind: '해라체', re: new RegExp(String.raw`[가-힣]*(?:으라|하라|보라|기라|리라|재라|쓰라|내라|주라|두라)` + END, 'g') },  // 읽으라 · 올리라
  { kind: '해요체', re: new RegExp(String.raw`[가-힣]*요` + END, 'g') },                              // 보세요 · 할까요 · 있어요
]

// 거를 목록 — 끝맺음처럼 보이지만 아닌 낱말(이유와 함께 짧게). 소스에 바이너리 · 서버 글을 글자로 옮겨 적은 인용이 생기면 그 낱말도 여기에
// 적는다(화면 글이 아니라 인용이라 그대로 둔다 — 그 글을 감싸는 화면 글만 합쇼체)
export const NOT_AN_ENDING: { re: RegExp; why: string }[] = [
  { re: /니다$/, why: '합쇼체 평서 「-습니다 · -ㅂ니다」' },
  { re: /니까\?$/, why: '합쇼체 의문 「-습니까?」' },
  { re: /마다$/, why: '조사 「마다」 — 「목록마다」' },
  { re: /(필요|개요|중요|주요|소요)$/, why: '명사 끝의 「요」 — 「재실행 필요」 · 「수십 초 소요」' },
]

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

describe('말투 — 콘솔 화면 글은 모두 합쇼체(설명 -ㅂ니다 · 지시 -십시오)', () => {
  it('규칙이 끝맺음을 가른다', () => {
    expect(toneProblems('파일이 없다')).toEqual([{ kind: '해라체', word: '없다' }])
    expect(toneProblems('받기가 켜졌나?').map((p) => p.word)).toEqual(['켜졌나?'])
    expect(toneProblems('함께 읽으라 — 근거는 로그에').map((p) => p.word)).toEqual(['읽으라'])
    expect(toneProblems('거르기를 풀어 보세요.')).toEqual([{ kind: '해요체', word: '보세요' }])
    expect(toneProblems('리포트를 삭제할까요?')).toEqual([{ kind: '해요체', word: '삭제할까요' }])
    // 합쇼체(설명 · 지시 · 금지) · 명사 · 조사 · 이어지는 말은 걸리지 않는다
    for (const ok of ['파일이 없습니다.', '삭제하시겠습니까?', '재실행 필요', '수십 초 소요', '목록마다', '없다는 뜻입니다', '0 보다 커야 합니다',
                      '둘 이상 골라 「나란히 비교」', '카메라', 'MPa · mm-t-s', '이메일과 비밀번호를 입력하십시오.', '거르기를 풀어 보십시오.',
                      '결론의 근거로 쓰지 마십시오.', '그 파일도 올리십시오(하위 폴더면 「폴더」 단추)']) {
      expect(toneProblems(ok), ok).toEqual([])
    }
  })

  it('JSX 글 · 템플릿 조각 · 따옴표를 모두 읽고 주석은 읽지 않는다', () => {
    const src = "// 주석은 없다\nexport const a = (x: number) => <div title=\"제목이다\">{x} 개를 옮겼다 {`${x} 줄이 남는다`}</div>\n"
    expect(screenTexts('t.tsx', src).flatMap((t) => toneProblems(t.text)).map((p) => p.word)).toEqual(['제목이다', '옮겼다', '남는다'])
  })

  // 길잡이 표 — MCP get_guide 와 콘솔 길잡이(GET /system/guide)가 함께 내는 글(사용자 결정 12-04 「guide.json 합쇼체로」). `_` 로 시작하는 칸은 주석이다
  it('길잡이 표(platform/mcp_server/guide.json)의 글도 합쇼체다', () => {
    const bad: string[] = []
    let texts = 0
    const walk = (v: unknown, at: string) => {
      if (typeof v === 'string') {
        if (/[가-힣]/.test(v)) texts++
        for (const p of toneProblems(v)) bad.push(`${at} ${p.kind} 「${p.word}」 — ${v.slice(0, 80)}`)
      } else if (Array.isArray(v)) v.forEach((x, i) => walk(x, `${at}[${i}]`))
      else if (v && typeof v === 'object') for (const [k, x] of Object.entries(v)) if (!k.startsWith('_')) walk(x, `${at}.${k}`)
    }
    walk(guideJson, 'guide')
    expect(texts).toBeGreaterThan(10)                               // 자리가 깨져 0 개를 읽고 초록이 되지 않게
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
})
