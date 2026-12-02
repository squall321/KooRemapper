// K파일 3D 뷰어 셈(meshView.ts)의 성질 시험 — 프런트에 시험 러너가 없어 tsc 로 옮겨 node 로 돌린다
//
// 돌리기: platform/frontend 에서
//   T=$(mktemp -d) && node_modules/.bin/tsc --outDir "$T" --module commonjs --target es2020 --strict \
//     --skipLibCheck src/modules/sessions/meshView.ts src/modules/sessions/meshView.check.ts && node "$T/meshView.check.js"
import {
  AXES, bounds2D, centerOf, extentAlong, norm3, parseKrsm, planeBasis, sectionSegments, sliceStops, toPlane2D,
  type PartRange,
} from './meshView'

let failed = 0
function check(name: string, ok: boolean, detail = ''): void {
  console.log(`${ok ? 'OK  ' : 'FAIL'} ${name}${ok || !detail ? '' : ' — ' + detail}`)
  if (!ok) failed++
}
const near = (a: number, b: number, tol = 1e-5) => Math.abs(a - b) <= tol

// 단위 정육면체(파트 7) — 꼭짓점 8 · 삼각형 12. 꼭짓점 i 의 좌표는 비트(x=bit0, y=bit1, z=bit2).
function cubeBuf(opts: { magic?: string; version?: number; badIndex?: boolean; truncate?: number } = {}): ArrayBuffer {
  const quads = [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]]
  const tris: number[] = []
  for (const [a, b, c, d] of quads) tris.push(a, b, c, a, c, d)
  if (opts.badIndex) tris[5] = 8
  const nv = 8, nt = 12
  const buf = new ArrayBuffer(20 + nv * 16 + nt * 16)
  const dv = new DataView(buf)
  const mg = opts.magic ?? 'KRSM'
  for (let i = 0; i < 4; i++) dv.setUint8(i, mg.charCodeAt(i))
  dv.setUint32(4, opts.version ?? 1, true); dv.setUint32(8, nv, true); dv.setUint32(12, nt, true); dv.setUint32(16, 1, true)
  for (let i = 0; i < nv; i++) {
    dv.setFloat32(20 + i * 12, i & 1, true); dv.setFloat32(24 + i * 12, (i >> 1) & 1, true); dv.setFloat32(28 + i * 12, (i >> 2) & 1, true)
    dv.setUint32(20 + nv * 12 + i * 4, 100 + i, true)
  }
  tris.forEach((v, i) => dv.setUint32(20 + nv * 16 + i * 4, v, true))
  for (let t = 0; t < nt; t++) dv.setUint32(20 + nv * 16 + nt * 12 + t * 4, 900 + Math.floor(t / 2), true)
  return opts.truncate ? buf.slice(0, buf.byteLength - opts.truncate) : buf
}

const m = parseKrsm(cubeBuf())
check('머리를 읽는다', m.nVertices === 8 && m.nTriangles === 12 && m.nParts === 1)
check('절점 · 요소 번호를 읽는다', m.nodeIds[3] === 103 && m.elemIds[11] === 905)
const throws = (f: () => unknown) => { try { f(); return false } catch { return true } }
check('표지가 틀리면 던진다', throws(() => parseKrsm(cubeBuf({ magic: 'XXXX' }))))
check('모르는 판이면 던진다', throws(() => parseKrsm(cubeBuf({ version: 2 }))))
check('잘린 파일이면 던진다', throws(() => parseKrsm(cubeBuf({ truncate: 4 }))))
check('없는 꼭짓점을 가리키면 던진다', throws(() => parseKrsm(cubeBuf({ badIndex: true }))))
check('짧은 파일이면 던진다', throws(() => parseKrsm(new ArrayBuffer(8))))

const R: PartRange[] = [{ pid: 7, first_triangle: 0, triangle_count: 12 }]
const ez = extentAlong(m, R, AXES.z)
check('Z 범위 0 ~ 1', !!ez && near(ez[0], 0) && near(ez[1], 1), String(ez))
const diag = norm3([1, 1, 1])
const ed = extentAlong(m, R, diag)
check('대각선 범위 0 ~ √3', !!ed && near(ed[0], 0) && near(ed[1], Math.sqrt(3)), String(ed))
const c = centerOf(m, R)
check('중심 (0.5, 0.5, 0.5)', !!c && c.every((x) => near(x, 0.5)), String(c))
check('빈 구간은 범위가 없다', extentAlong(m, [{ pid: 1, first_triangle: 0, triangle_count: 0 }], AXES.z) === null)

function perimeter(seg: Float32Array): number {
  let L = 0
  for (let i = 0; i < seg.length; i += 6) L += Math.hypot(seg[i + 3] - seg[i], seg[i + 4] - seg[i + 1], seg[i + 5] - seg[i + 2])
  return L
}
const mid = sectionSegments(m, R, { n: AXES.z, d: 0.5 }).get(7)
check('Z=0.5 단면은 둘레 4 인 정사각형', !!mid && near(perimeter(mid), 4), mid ? String(perimeter(mid)) : 'none')
check('Z=0.5 단면 선분은 모두 Z=0.5 위', !!mid && Array.from({ length: mid.length / 3 }, (_, i) => mid[i * 3 + 2]).every((z) => near(z, 0.5)))
check('밖의 평면은 단면이 없다', sectionSegments(m, R, { n: AXES.z, d: 2 }).size === 0)
const onFace = sectionSegments(m, R, { n: AXES.z, d: 0 }).get(7)
check('면에 딱 걸린 평면도 NaN 없이 유한한 선', !onFace || Array.from(onFace).every(Number.isFinite))
const dg = sectionSegments(m, R, { n: diag, d: Math.sqrt(3) / 2 }).get(7)
check('대각 평면 단면(정육각형) 둘레 = 6 × √2/2', !!dg && near(perimeter(dg), 6 * Math.SQRT1_2, 1e-4), dg ? String(perimeter(dg)) : 'none')

const bz = planeBasis(AXES.z), bx = planeBasis(AXES.x)
check('Z 면의 평면 축은 X · Y', bz.u[0] === 1 && bz.v[1] === 1)
check('X 면의 평면 축은 Y · Z', bx.u[1] === 1 && bx.v[2] === 1)
const bd = planeBasis(diag)
check('비스듬한 면의 축은 서로 · 법선과 직교하는 단위 벡터',
  near(Math.hypot(...bd.u), 1) && near(Math.hypot(...bd.v), 1) && near(bd.u[0] * bd.v[0] + bd.u[1] * bd.v[1] + bd.u[2] * bd.v[2], 0)
  && near(bd.u[0] * diag[0] + bd.u[1] * diag[1] + bd.u[2] * diag[2], 0))
const flat = toPlane2D(mid!, bz)
const bb = bounds2D([flat])
check('평면 좌표 bbox 는 (0,0) ~ (1,1)', !!bb && near(bb[0], 0) && near(bb[1], 0) && near(bb[2], 1) && near(bb[3], 1), String(bb))
const moved = bounds2D([toPlane2D(mid!, bz, [10, 0, 0])])
check('옮김(중심 맞추기)이 평면 좌표에 더해진다', !!moved && near(moved[0], 10) && near(moved[2], 11))
check('빈 점들은 bbox 가 없다', bounds2D([new Float32Array(0)]) === null)

const st = sliceStops(0, 10, 5)
check('막대 칸은 칸 가운데(양 끝 안쪽)', st.length === 5 && near(st[0], 1) && near(st[4], 9), String(st))
check('칸 수가 0 이하면 하나', sliceStops(0, 1, 0).length === 1)

console.log(failed ? `\n${failed} FAIL` : '\nALL OK')
if (failed) throw new Error(`${failed} 실패`)
