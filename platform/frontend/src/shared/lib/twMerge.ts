// Tailwind 클래스 충돌 정리(작은 tailwind-merge) — 뒤에 준 것이 이긴다: 공용 Input/Select 의 w-full 을 넘긴 w-24 가 덮게
//
// 다루는 묶음만 다룬다 — 폭 · 높이(min/max 포함) · 안쪽/바깥 여백 · 간격 · 글자 크기 · 굵기 · 글자 색 · 글자 정렬 · 배경 색 · display.
// 그 밖의 클래스는 손대지 않는다(모르는 것을 지우는 것보다 둘 다 두는 쪽이 안전하다). 변형 머리(hover: · lg: …)는 묶음 이름에 붙여
// 따로 센다. 순서 — Tailwind 스타일시트에서 p 다음 px · py 다음 pt … 이므로 뒤의 p 는 앞의 px · pt 를 지우고, 뒤의 px 는 앞의 pl · pr 를 지운다.
const SIZES = new Set(['xs', 'sm', 'base', 'lg', 'xl', '2xl', '3xl', '4xl', '5xl', '6xl', '7xl', '8xl', '9xl'])
const ALIGN = new Set(['left', 'center', 'right', 'justify', 'start', 'end'])
const DISPLAY = new Set(['block', 'inline-block', 'inline', 'flex', 'inline-flex', 'grid', 'inline-grid', 'hidden', 'table', 'contents'])
const BG_NOT_COLOR = /^bg-(gradient|clip|none|cover|contain|center|fixed|local|scroll|no-repeat|repeat|origin|blend|opacity|auto|top|bottom|left|right)/
const SPACING = /^(min-w|min-h|max-w|max-h|w|h|size|px|py|pt|pr|pb|pl|ps|pe|p|mx|my|mt|mr|mb|ml|ms|me|m|gap-x|gap-y|gap|space-x|space-y)-/
const WEIGHTS = new Set(['thin', 'extralight', 'light', 'normal', 'medium', 'semibold', 'bold', 'extrabold', 'black'])
// 뒤에 오면 앞의 것을 지우는 넓은 묶음 → 그 안의 좁은 묶음
const COVERS: Record<string, string[]> = {
  p: ['px', 'py', 'pt', 'pr', 'pb', 'pl', 'ps', 'pe'], px: ['pr', 'pl', 'ps', 'pe'], py: ['pt', 'pb'],
  m: ['mx', 'my', 'mt', 'mr', 'mb', 'ml', 'ms', 'me'], mx: ['mr', 'ml', 'ms', 'me'], my: ['mt', 'mb'],
  gap: ['gap-x', 'gap-y'], size: ['w', 'h'],
}

function split(cls: string): [string, string] {
  // 변형 머리 — 대괄호 안의 쌍점(text-[a:b])은 머리가 아니다
  let depth = 0, cut = -1
  for (let i = 0; i < cls.length; i++) {
    const c = cls[i]
    if (c === '[') depth++
    else if (c === ']') depth--
    else if (c === ':' && depth === 0) cut = i
  }
  return cut >= 0 ? [cls.slice(0, cut + 1), cls.slice(cut + 1)] : ['', cls]
}

/** 클래스 하나의 묶음 이름(변형 머리 포함) — 다루지 않는 클래스면 null. */
export function groupOf(cls: string): string | null {
  const [v0, raw] = split(cls)
  // !(important)은 따로 센다 — 보통 클래스와 겨루지 않는다
  const variant = raw.startsWith('!') ? `${v0}!` : v0
  let base = raw.startsWith('!') ? raw.slice(1) : raw
  if (base.startsWith('-')) base = base.slice(1)
  if (DISPLAY.has(base)) return variant + 'display'
  if (base === 'space-x-reverse' || base === 'space-y-reverse') return null
  const sp = SPACING.exec(base)
  if (sp) return variant + sp[1]
  if (base.startsWith('font-') && WEIGHTS.has(base.slice(5))) return variant + 'font-weight'
  if (base.startsWith('text-')) {
    const v = base.slice(5)
    // text-sm/6(줄 높이 붙은 크기) · text-[11px] · text-[.8rem] 은 크기다
    if (SIZES.has(v.split('/')[0]) || /^\[[\d.]/.test(v)) return variant + 'text-size'
    if (ALIGN.has(v)) return variant + 'text-align'
    if (/^(ellipsis|clip|wrap|nowrap|balance|pretty)$/.test(v)) return null
    return variant + 'text-color'
  }
  if (base.startsWith('bg-') && !BG_NOT_COLOR.test(base)) return variant + 'bg-color'
  return null
}

/** 공백으로 나눈 클래스 목록을 뒤에서부터 보며 충돌하는 앞의 것을 버린다. */
export function twMerge(classes: string): string {
  const list = classes.split(/\s+/).filter(Boolean)
  const seen = new Set<string>()
  const keep: string[] = []
  for (let i = list.length - 1; i >= 0; i--) {
    const cls = list[i]
    const g = groupOf(cls)
    if (g == null) { keep.push(cls); continue }
    const [v0, raw] = split(cls)
    const variant = raw.startsWith('!') ? `${v0}!` : v0
    const bare = g.slice(variant.length)
    const coveredLater = Object.entries(COVERS).some(([wide, narrow]) => narrow.includes(bare) && seen.has(variant + wide))
    if (seen.has(g) || coveredLater) continue
    seen.add(g)
    keep.push(cls)
  }
  return keep.reverse().join(' ')
}
