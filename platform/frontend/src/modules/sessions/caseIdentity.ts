// 리포트의 케이스(각도 · 충격 위치)와 파트를 사람이 읽는 이름으로 — 케이스 표 · 지도 · 분석 · 해석 온톨로지 칸이 같이 쓴다

/** 덱의 파트 이름 「PKG\\Motor」 → 「PKG · Motor」 */
export const niceName = (name: string | null | undefined) => (name ?? '').replace(/\s*\\+\s*/g, ' · ').trim()

/** 전각도 낙하는 각도 이름, 부분충격은 위치(pos_id, 없으면 면) — 둘 다 없으면 fallback(보통 case_key). */
export function identityLabel(identity: unknown, fallback: string): string {
  const id = (identity ?? {}) as { angle?: { name?: string }; face?: string; pos_id?: string }
  if (id.angle?.name) return id.angle.name
  if (id.face || id.pos_id) return id.pos_id ?? id.face ?? fallback
  return fallback
}

const FACES: [string, [number, number, number]][] = [
  ['뒷면', [0, 0, -1]], ['앞면', [0, 0, 1]], ['오른쪽', [1, 0, 0]], ['왼쪽', [-1, 0, 0]], ['위쪽', [0, 1, 0]], ['아래쪽', [0, -1, 0]],
]
/** 그 면의 덱 축 — 이름은 보는 사람 기준이라 x · y 가 덱과 반대다(F3_Right 는 덱의 -X 로 떨어진다). 차례는 X · Y · Z */
export const DECK_AXIS: [string, string][] = [['오른쪽', '-X'], ['왼쪽', '+X'], ['위쪽', '-Y'], ['아래쪽', '+Y'], ['뒷면', '-Z'], ['앞면', '+Z']]
export const deckAxis = (faces: string[]) => DECK_AXIS.filter(([n]) => faces.includes(n)).map(([, a]) => a).join('')
const SHAPE = ['', '', ' 모서리', ' 꼭짓점']
const S = [-1, 0, 1]
const BASES = S.flatMap((x) => S.flatMap((y) => S.map((z) => [x, y, z] as [number, number, number]))).filter((b) => b.some(Boolean))
const dot = (a: readonly number[], b: readonly number[]) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

/** 방향 지도의 경도 · 위도(도) → 실제로 떨어진 쪽 「뒷면 · 오른쪽 모서리(덱 -X-Z)」. 26 기준 방향 가운데 가장 가까운 것이고 10° 넘게 떨어지면 「근처」 를 붙인다
 *  (서버 app/reports/headline.py 의 direction 과 같은 말 — 고치면 함께 고친다). */
export function wayOf(lon: number, lat: number): string {
  const lo = (lon * Math.PI) / 180, la = (lat * Math.PI) / 180
  const v = [Math.cos(la) * Math.sin(lo), Math.sin(la), -Math.cos(la) * Math.cos(lo)]
  const near = (b: readonly number[]) => dot(v, b) / Math.hypot(...b)
  const best = BASES.reduce((a, b) => (near(b) > near(a) + 1e-12 ? b : a))
  const far = (Math.acos(Math.min(1, near(best))) * 180) / Math.PI > 10
  const faces = FACES.filter(([, f]) => dot(best, f) > 0).map(([n]) => n)
  return `${faces.join(' · ')}${SHAPE[best.filter(Boolean).length]}${far ? ' 근처' : ''}(덱 ${deckAxis(faces)})`
}

/** 전각도 케이스가 실제로 떨어진 쪽 — 각도가 없는 케이스는 null. */
export function identityWay(identity: unknown): string | null {
  const a = ((identity ?? {}) as { angle?: { lon?: number | null; lat?: number | null } }).angle
  return typeof a?.lon === 'number' && typeof a?.lat === 'number' ? wayOf(a.lon, a.lat) : null
}
