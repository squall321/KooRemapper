// K파일 3D 뷰어의 순수 셈 — KRSM 표면 바이너리 풀기 · 평면 단면선(삼각형 ∩ 평면) · 부품의 방향 범위 · 평면 좌표
//
// 표면은 바이너리 `surfmesh` 가 낸 **파트별 경계면**이다 — 파트 사이 경계면은 양쪽 파트에 하나씩 있어, 평면으로 자르면 층마다 선이 나온다.
// 여기 단면선은 표면 삼각형과 평면의 교선이라 훑어보기용이다. 정확한 비교는 서버의 `section` 엔진(모서리 ∩ 평면)이 그린 그림으로 한다.

export interface Krsm {
  nVertices: number
  nTriangles: number
  nParts: number
  positions: Float32Array   // xyz × nVertices
  nodeIds: Uint32Array      // 꼭짓점마다 덱의 절점 번호
  indices: Uint32Array      // 삼각형마다 꼭짓점 셋
  elemIds: Uint32Array      // 삼각형마다 덱의 요소 번호
}

export interface PartRange { pid: number; first_triangle: number; triangle_count: number }

export type Vec3 = [number, number, number]
export interface Plane { n: Vec3; d: number }   // dot(n, p) = d 인 점들 — n 은 단위 벡터

const HEADER = 20

/** KRSM v1(리틀 엔디언 — 브라우저 형식 배열도 리틀 엔디언이다)을 푼다. 크기 · 꼴이 틀리면 던진다(반쯤 그리지 않는다). */
export function parseKrsm(buf: ArrayBuffer): Krsm {
  if (buf.byteLength < HEADER) throw new Error(`표면 파일이 너무 짧습니다(${buf.byteLength} 바이트)`)
  const dv = new DataView(buf)
  const magic = String.fromCharCode(dv.getUint8(0), dv.getUint8(1), dv.getUint8(2), dv.getUint8(3))
  if (magic !== 'KRSM') throw new Error(`표면 파일 표지가 KRSM 이 아닙니다(${JSON.stringify(magic)})`)
  const version = dv.getUint32(4, true)
  if (version !== 1) throw new Error(`표면 파일 판 ${version} 을 모릅니다(1 만 읽습니다)`)
  const nv = dv.getUint32(8, true), nt = dv.getUint32(12, true), np = dv.getUint32(16, true)
  const want = HEADER + nv * 12 + nv * 4 + nt * 12 + nt * 4
  if (buf.byteLength !== want) throw new Error(`표면 파일 크기가 머리와 다릅니다(${buf.byteLength} ≠ ${want})`)
  const positions = new Float32Array(buf, HEADER, nv * 3)
  const nodeIds = new Uint32Array(buf, HEADER + nv * 12, nv)
  const indices = new Uint32Array(buf, HEADER + nv * 16, nt * 3)
  const elemIds = new Uint32Array(buf, HEADER + nv * 16 + nt * 12, nt)
  for (let i = 0; i < indices.length; i++) {
    if (indices[i] >= nv) throw new Error(`삼각형 ${Math.floor(i / 3)} 이 없는 꼭짓점 ${indices[i]} 을 가리킵니다`)
  }
  return { nVertices: nv, nTriangles: nt, nParts: np, positions, nodeIds, indices, elemIds }
}

export function dot(a: Vec3, b: Vec3): number { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2] }
export function norm3(a: Vec3): Vec3 {
  const l = Math.hypot(a[0], a[1], a[2])
  if (!(l > 0)) throw new Error('방향이 0 벡터입니다')
  return [a[0] / l, a[1] / l, a[2] / l]
}
function cross(a: Vec3, b: Vec3): Vec3 { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]] }

export const AXES: Record<'x' | 'y' | 'z', Vec3> = { x: [1, 0, 0], y: [0, 1, 0], z: [0, 0, 1] }

/** 평면 위 2D 축(u, v). 축에 맞는 평면은 늘 같은 축을 쓴다(X 면 → Y · Z, Y 면 → X · Z, Z 면 → X · Y) — 그림과 읽는 법이 같게. */
export function planeBasis(n: Vec3): { u: Vec3; v: Vec3 } {
  const a = n.map(Math.abs)
  if (a[0] > 0.9999) return { u: [0, 1, 0], v: [0, 0, 1] }
  if (a[1] > 0.9999) return { u: [1, 0, 0], v: [0, 0, 1] }
  if (a[2] > 0.9999) return { u: [1, 0, 0], v: [0, 1, 0] }
  const helper: Vec3 = a[2] < 0.9 ? [0, 0, 1] : [1, 0, 0]
  const u = norm3(cross(helper, n))
  return { u, v: cross(n, u) }
}

/** 파트 표(삼각형 구간)에서 pid → 구간. */
export function rangeOf(ranges: PartRange[]): Map<number, PartRange> {
  return new Map(ranges.map((r) => [r.pid, r]))
}

/** 한 파트(또는 여러 파트)가 방향 n 으로 걸친 범위 [min, max] — 막대의 처음 · 끝. 삼각형이 없으면 null. */
export function extentAlong(m: Krsm, ranges: PartRange[], n: Vec3): [number, number] | null {
  let lo = Infinity, hi = -Infinity
  const p = m.positions
  for (const r of ranges) {
    const end = (r.first_triangle + r.triangle_count) * 3
    for (let i = r.first_triangle * 3; i < end; i++) {
      const k = m.indices[i] * 3
      const s = n[0] * p[k] + n[1] * p[k + 1] + n[2] * p[k + 2]
      if (s < lo) lo = s
      if (s > hi) hi = s
    }
  }
  return lo <= hi ? [lo, hi] : null
}

/** 파트들의 중심(꼭짓점 bbox 의 가운데). */
export function centerOf(m: Krsm, ranges: PartRange[]): Vec3 | null {
  const xs = [0, 1, 2].map((a) => extentAlong(m, ranges, AXES['xyz'[a] as 'x' | 'y' | 'z']))
  if (xs.some((e) => e === null)) return null
  return xs.map((e) => (e![0] + e![1]) / 2) as Vec3
}

/**
 * 평면과 파트 표면의 교선 — 파트마다 선분 끝점(xyz 둘 = 6 수)을 이어 붙인 배열.
 * 평면에 딱 걸린 꼭짓점은 아주 조금 + 쪽으로 친다 — 걸린 점 하나로 선분이 둘 겹치거나 0 길이 선분이 생기지 않게.
 */
export function sectionSegments(m: Krsm, ranges: PartRange[], plane: Plane): Map<number, Float32Array> {
  const out = new Map<number, Float32Array>()
  const p = m.positions, n = plane.n, d = plane.d
  const eps = 1e-9 * (1 + Math.abs(d))
  const sd = (k: number) => {
    const s = n[0] * p[k] + n[1] * p[k + 1] + n[2] * p[k + 2] - d
    return Math.abs(s) < eps ? eps : s
  }
  for (const r of ranges) {
    const segs: number[] = []
    const end = r.first_triangle + r.triangle_count
    for (let t = r.first_triangle; t < end; t++) {
      const ka = m.indices[t * 3] * 3, kb = m.indices[t * 3 + 1] * 3, kc = m.indices[t * 3 + 2] * 3
      const da = sd(ka), db = sd(kb), dc = sd(kc)
      if ((da > 0 && db > 0 && dc > 0) || (da < 0 && db < 0 && dc < 0)) continue
      const pts: number[] = []
      const edge = (k1: number, d1: number, k2: number, d2: number) => {
        if ((d1 > 0) === (d2 > 0)) return
        const s = d1 / (d1 - d2)
        pts.push(p[k1] + s * (p[k2] - p[k1]), p[k1 + 1] + s * (p[k2 + 1] - p[k1 + 1]), p[k1 + 2] + s * (p[k2 + 2] - p[k1 + 2]))
      }
      edge(ka, da, kb, db)
      edge(kb, db, kc, dc)
      edge(kc, dc, ka, da)
      if (pts.length === 6) segs.push(...pts)
    }
    if (segs.length) out.set(r.pid, new Float32Array(segs))
  }
  return out
}

/** 3D 선분 끝점들을 평면 좌표(u, v)로. offset 은 두 번째 덱을 옮겨 겹칠 때(중심 맞추기)의 옮김. */
export function toPlane2D(seg: Float32Array, basis: { u: Vec3; v: Vec3 }, offset: Vec3 = [0, 0, 0]): Float32Array {
  const o = new Float32Array((seg.length / 3) * 2)
  for (let i = 0, j = 0; i < seg.length; i += 3, j += 2) {
    const x = seg[i] + offset[0], y = seg[i + 1] + offset[1], z = seg[i + 2] + offset[2]
    o[j] = basis.u[0] * x + basis.u[1] * y + basis.u[2] * z
    o[j + 1] = basis.v[0] * x + basis.v[1] * y + basis.v[2] * z
  }
  return o
}

/** 2D 점들의 bbox — [umin, vmin, umax, vmax]. 비면 null. */
export function bounds2D(arrs: Float32Array[]): [number, number, number, number] | null {
  let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity
  for (const xy of arrs) {
    for (let i = 0; i < xy.length; i += 2) {
      if (xy[i] < a) a = xy[i]
      if (xy[i] > c) c = xy[i]
      if (xy[i + 1] < b) b = xy[i + 1]
      if (xy[i + 1] > d) d = xy[i + 1]
    }
  }
  return a <= c ? [a, b, c, d] : null
}

/** 막대의 칸 — 범위를 steps 칸으로 나눈 위치들(양 끝은 표면에 딱 걸리지 않게 칸 반만큼 안쪽에서 시작 · 끝). */
export function sliceStops(lo: number, hi: number, steps: number): number[] {
  const n = Math.max(1, Math.floor(steps))
  const w = (hi - lo) / n
  return Array.from({ length: n }, (_, i) => lo + w * (i + 0.5))
}
