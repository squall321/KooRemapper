// 물리량과 때를 사람이 읽을 글로 — 유효 숫자 셋, 크기에 맞는 단위(서버의 grams() · seconds_text() 와 같은 규칙)
const NONE = '—'

function amount(x: number | null | undefined, units: [number, string][]): string {
  if (x == null || !Number.isFinite(x)) return NONE
  const [scale, name] = units.find(([s]) => Math.abs(x) >= s * 0.9995) ?? units[units.length - 1]
  return `${sig(x / scale)} ${name}`
}

/** 유효 숫자 셋 — 12,345 · 12.3 · 0.0123. */
export function sig(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return NONE
  // 자릿수는 반올림한 값으로 센다 — 0.9997 은 「1.000」 이 아니라 「1.00」 이다
  const digits = v ? Math.max(0, Math.min(6, 2 - Math.floor(Math.log10(Math.abs(Number(v.toPrecision(3))))))) : 0
  return v.toLocaleString('ko-KR', { maximumFractionDigits: digits, minimumFractionDigits: Math.min(digits, 4) })
}

export const fmtMass = (g: number | null | undefined) => amount(g, [[1e3, 'kg'], [1, 'g'], [1e-3, 'mg'], [1e-6, 'µg']])
export const fmtSeconds = (s: number | null | undefined) => amount(s, [[1, 's'], [1e-3, 'ms'], [1e-6, 'µs'], [1e-9, 'ns']])
export const fmtCount = (n: number | null | undefined) => (n == null ? NONE : Math.round(n).toLocaleString('ko-KR'))
export const fmtSize = (v: number[] | null | undefined, unit = ' mm') => (v?.length ? v.map((x) => sig(x)).join(' × ') + unit : NONE)

/** 지난 시간 — 「3분 전」 · 「어제」 · 「12월 24일」. 정확한 때는 부르는 쪽이 title 로 남긴다. */
export function fmtAgo(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return NONE
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return NONE
  const min = Math.round((now - t) / 60_000)
  if (min < 1) return '방금'
  if (min < 60) return `${min}분 전`
  if (min < 60 * 24) return `${Math.floor(min / 60)}시간 전`
  const days = Math.floor(min / 1440)
  if (days === 1) return '어제'
  if (days < 7) return `${days}일 전`
  const d = new Date(t)
  return d.toLocaleDateString('ko-KR', { ...(d.getFullYear() === new Date(now).getFullYear() ? {} : { year: 'numeric' }), month: 'long', day: 'numeric' })
}
