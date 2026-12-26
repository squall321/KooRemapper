// 부품 리스크의 공간 컨텍스트 시각화 — 낙하 방향(구면)·충격 위치(디바이스)에 값 마커.
import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { QueryError } from '@/shared/components/QueryError'
import { Download } from 'lucide-react'
import { reportGeometry, reportQuery } from '@/shared/api/endpoints'
import type { Report, ReportFact, ReportGeometry } from '@/shared/api/types'
import { Button, Input, Select, Spinner } from '@/shared/ui/ui'
import type { GlobePoint } from './SphereGlobe3D'
import { reportUnits, type ReportUnits } from '@/modules/reports/units'
import { deckAxis, identityWay, niceName, wayOf } from './caseIdentity'
import { levelOf, lonLatGrid, makeField, ratioOf, topN, type Field, type Level, type Sample } from './sphereRisk'
import { downloadBlob } from '@/shared/lib/download'
import { cn } from '@/shared/lib/cn'
import { useWidth } from '@/shared/lib/useWidth'

// 값이 없는 지표는 조회 시 빈 결과로 안내되므로, 리포트에 있으면 자동으로 채워진다.
const METRICS: { v: string; name: string; unit: (u: ReportUnits) => string }[] = [
  { v: 'peak_stress', name: '응력', unit: (u) => u.stress },
  { v: 'peak_g', name: '가속도', unit: () => 'G' },
  { v: 'peak_disp', name: '변위', unit: (u) => u.disp },
  { v: 'peak_strain', name: '변형률', unit: () => '' },
  { v: 'peak_plastic_strain', name: '소성 변형률', unit: () => '' },
  { v: 'peak_vel', name: '속도', unit: (u) => u.vel },
  { v: 'peak_ie', name: '내부 에너지', unit: (u) => u.energy },
  { v: 'peak_ke', name: '운동 에너지', unit: (u) => u.energy },
]
const withUnit = (name: string, unit: string) => (unit ? `${name}(${unit})` : name)

/** 값 → 색 — 한 색의 옅은 쪽에서 진한 쪽으로(클수록 진하다). 흑백으로 찍어도 차례가 남는다. */
const RAMP = [[204, 227, 253], [132, 185, 243], [51, 140, 237], [23, 87, 172], [14, 61, 126]]
export function heat(t: number): string {
  const c = Math.max(0, Math.min(1, t)) * (RAMP.length - 1)
  const i = Math.min(RAMP.length - 2, Math.floor(c))
  return `rgb(${RAMP[i].map((a, k) => Math.round(a + (RAMP[i + 1][k] - a) * (c - i))).join(',')})`
}

/** 물리량 크기에 맞춘 값 포맷 — 응력(수백)부터 변형률(수천분의 1)까지 '0' 뭉개짐 방지. */
export function fmtVal(v: number): string {
  const a = Math.abs(v)
  if (a === 0) return '0'
  if (a >= 100) return Math.round(v).toLocaleString('en-US')
  if (a >= 1) return v.toFixed(2)
  if (a >= 1e-3) return v.toFixed(4)
  return v.toExponential(1)
}

function factLabel(f: ReportFact): string {
  const a = (f.identity as { angle?: { name?: string } })?.angle
  if (a?.name) return a.name
  const id = f.identity as { face?: string; pos_x?: number; pos_y?: number } | null
  if (id?.face) return `${id.face} (${id.pos_x ?? '?'},${id.pos_y ?? '?'})`
  return f.case_key
}

type Plot = { w: number; h: number; inner: JSX.Element; note?: string; maxWidth?: number }

/** 색→값 매핑 범례를 <g> 로(자립 SVG 안에 함께 구워 내보내기 가능). */
function legendGroup(vmin: number, vmax: number, unit: string, x: number, y: number): JSX.Element {
  const stops = Array.from({ length: 12 }, (_, i) => i / 11)
  return (
    <g transform={`translate(${x},${y})`}>
      {stops.map((t, i) => <rect key={i} x={t * 168} y={0} width={168 / 11 + 0.6} height={8} fill={heat(t)} />)}
      <text x={0} y={20} fontSize="11" fill="#666" textAnchor="start">{fmtVal(vmin)}</text>
      <text x={84} y={20} fontSize="11" fill="#666" textAnchor="middle">{unit}</text>
      <text x={168} y={20} fontSize="11" fill="#666" textAnchor="end">{fmtVal(vmax)}</text>
    </g>
  )
}

/** 전각도 케이스의 방향 지도 좌표(도) — 서버가 자세에서 세어 저장한 값이다(가운데가 뒷면 · 90° 가 오른쪽 · 위도 90° 가 위쪽). */
function sphereLonLat(f: ReportFact): { lon: number; lat: number } {
  const a = (f.identity as { angle?: { lon?: number; lat?: number } })?.angle ?? {}
  return { lon: a.lon ?? 0, lat: a.lat ?? 0 }
}

const angName = (f: ReportFact) => (f.identity as { angle?: { name?: string } })?.angle?.name ?? f.case_key

// 방향 지도의 경도가 가리키는 면
const LANDMARKS: [string, number][] = [['앞면', -180], ['왼쪽', -90], ['뒷면', 0], ['오른쪽', 90], ['앞면', 180]]

interface SphereExtras {
  fill: string | null                        // 보간 격자 그림(data URL) — null 이면 채우지 않는다
  levelOf: (f: ReportFact) => Level | null   // 허용값이 없으면 늘 null
  selectedKey: string | null
  onSelect: (key: string) => void
}

/** 전각도 낙하 — 등장방형(경도×위도)에 각 방향을 값으로 색칠하고 어느 면으로 떨어졌는지를 축에 적는다. 최악은 고리와 값, 임계는 테두리의 모양.
 *  채움(보간)은 표본 사이 추정이라 판정 · 최악은 표본 값으로만 한다. `width` 는 그림 안의 단위 — 좁은 자리에는 작게 주어 글자가 줄지 않게 한다. */
export function spherePlot(facts: ReportFact[], colorOf: (f: ReportFact) => string, worst: ReportFact | null,
                           unit: string, fmt: (v: number) => string, ex: SphereExtras, width = 720): Plot {
  const L = 48, R = 14, T = 14, B = 37, W = width, mw = W - L - R, mh = mw / 2, H = T + mh + B
  const sx = (lon: number) => L + ((lon + 180) / 360) * mw
  const sy = (lat: number) => T + ((90 - lat) / 180) * mh
  const r = facts.length > 400 ? 2.8 : 4.4
  const sel = ex.selectedKey ? facts.find((f) => f.case_key === ex.selectedKey) : undefined
  const grid = { stroke: ex.fill ? '#fff' : '#e7e7e7', strokeOpacity: ex.fill ? 0.5 : 1 }
  // 글자 · 고리에 흰 둘레를 준다 — 진한 채움 위에서도 읽힌다
  const mark = (f: ReportFact, ring: number, color: string, text: string, dy: number) => {
    const { lon, lat } = sphereLonLat(f)
    const x = sx(lon), y = sy(lat), gap = ring + 5
    // 이름표가 그림 밖으로 잘리지 않게 — 오른쪽에 들면 오른쪽, 아니면 왼쪽, 둘 다 좁으면 점의 위아래 가운데(폭은 어림: 한글 11.5 · 그 밖 7)
    const tw = [...text].reduce((n, ch) => n + (ch.charCodeAt(0) > 0x2000 ? 11.5 : 7), 0)
    const [tx, ty, anchor] = x + gap + tw <= W ? [x + gap, y + dy, 'start' as const] : x - gap - tw >= 0 ? [x - gap, y + dy, 'end' as const]
      : [Math.max(tw / 2, Math.min(W - tw / 2, x)), lat > 0 ? y + ring + 15 : y - ring - 6, 'middle' as const]
    return (
      <g>
        <circle cx={x} cy={y} r={ring} fill="none" stroke="#fff" strokeWidth={4} />
        <circle cx={x} cy={y} r={ring} fill="none" stroke={color} strokeWidth={2} />
        <text x={tx} y={Math.max(T + 12, Math.min(T + mh - 5, ty))} textAnchor={anchor}
              fontSize="12" fontWeight="600" fill={color} stroke="#fff" strokeWidth={3} paintOrder="stroke" strokeLinejoin="round">{text}</text>
      </g>
    )
  }
  const inner = (
    <g>
      {ex.fill && <image href={ex.fill} x={L} y={T} width={mw} height={mh} preserveAspectRatio="none" />}
      {[-45, 0, 45].map((lat) => <line key={`la${lat}`} x1={L} x2={L + mw} y1={sy(lat)} y2={sy(lat)} {...grid} strokeWidth={lat ? 0.6 : 1} />)}
      {[-135, -90, -45, 0, 45, 90, 135].map((lon) => <line key={`lo${lon}`} y1={T} y2={T + mh} x1={sx(lon)} x2={sx(lon)} {...grid} strokeWidth={lon % 90 ? 0.6 : 1} />)}
      <rect x={L} y={T} width={mw} height={mh} fill="none" stroke="#c2c2c2" />
      {LANDMARKS.map(([name, lon], i) => (
        <text key={i} textAnchor={lon === -180 ? 'start' : lon === 180 ? 'end' : 'middle'} fontSize="12" fill="#555">
          <tspan x={sx(lon)} y={T + mh + 17}>{name}</tspan><tspan x={sx(lon)} dy="13" fontSize="11" fill="#777">{deckAxis([name])}</tspan>
        </text>
      ))}
      {([['위쪽', T + 10], ['아래쪽', T + mh - 13]] as const).map(([name, y]) => (
        <text key={name} textAnchor="end" fontSize="12" fill="#555"><tspan x={L - 7} y={y}>{name}</tspan><tspan x={L - 7} dy="13" fontSize="11" fill="#777">{deckAxis([name])}</tspan></text>
      ))}
      {facts.map((f, i) => {
        const { lon, lat } = sphereLonLat(f)
        const lv = ex.levelOf(f)
        // 임계는 색만이 아니라 모양으로도 — 초과 굵은 테두리, 경고 점선 테두리(색각 안전 램프 위라)
        return (
          <circle key={i} cx={sx(lon)} cy={sy(lat)} r={lv === 'exceed' ? r + 1.2 : r} fill={colorOf(f)}
                  stroke={lv ? (lv === 'ok' ? '#fff' : '#111') : '#fff'} strokeWidth={lv === 'exceed' ? 2.2 : lv === 'warn' ? 1.5 : 1}
                  strokeDasharray={lv === 'warn' ? '2.4 1.6' : undefined}
                  style={{ cursor: 'pointer' }} onClick={() => ex.onSelect(f.case_key)}>
            <title>{`${angName(f)} · ${wayOf(lon, lat)} · ${fmt(f.value)} ${unit}`}</title>
          </circle>
        )
      })}
      {sel && sel !== worst && mark(sel, r + 5, '#c2255c', angName(sel), 16)}
      {worst && mark(worst, r + 4, '#111', `${angName(worst)} · ${fmt(worst.value)} ${unit}`, -8)}
      {sel && sel === worst && (() => { const { lon, lat } = sphereLonLat(sel); return <circle cx={sx(lon)} cy={sy(lat)} r={r + 8} fill="none" stroke="#c2255c" strokeWidth={2} /> })()}
    </g>
  )
  return { w: W, h: H, inner, maxWidth: 1000, note: ex.fill ? '채움은 표본 사이 보간(추정)입니다 — 판정 · 순위 · 최악은 표본 값으로 합니다.' : undefined }
}

/** 전위치 부분충격 — 디바이스 외곽선 + 선택 부품 footprint + 충격 위치 값 마커.
 *  종횡비를 보존(늘어남 방지)하고, bbox 결측 시 외곽선/footprint 로 범위를 유추한다. */
function devicePlot(facts: ReportFact[], norm: (v: number) => number, worst: ReportFact | null,
                    unit: string, fmt: (v: number) => string,
                    geom: ReportGeometry | undefined, partId: number): Plot {
  const W = 300, H = 240, pad = 16
  const partRec = geom?.parts.find((p) => p.part_id === partId)
  const partFp = partRec?.footprint ?? null
  // ★합성 footprint 는 **실측 형상이 아니다** — 상류가 파트 id 해시로 지어낸 사각형이다.
  //   같은 초록 채움으로 그리면 "부품이 여기 있다" 는 거짓이 된다. 점선 외곽 + 글자로 가린다.
  const fpSynth = partRec?.synthetic_footprint === true
  const pos = (f: ReportFact) => {
    const id = f.identity as { pos_x?: number; pos_y?: number } | null
    return { x: id?.pos_x ?? 0, y: id?.pos_y ?? 0 }
  }
  // 범위: bbox 우선, 없으면 외곽선+footprint+위치에서 유추.
  const bb = geom?.device_bbox
  let xr: [number, number], yr: [number, number]
  if (bb) { xr = [bb.xmin, bb.xmax]; yr = [bb.ymin, bb.ymax] } else {
    const xs: number[] = [], ys: number[] = []
    for (const pt of geom?.device_outline ?? []) { xs.push(pt[0]); ys.push(pt[1]) }
    for (const pt of partFp ?? []) { xs.push(pt[0]); ys.push(pt[1]) }
    for (const f of facts) { const p = pos(f); xs.push(p.x); ys.push(p.y) }
    xr = xs.length ? [Math.min(...xs), Math.max(...xs)] : [-50, 50]
    yr = ys.length ? [Math.min(...ys), Math.max(...ys)] : [-40, 40]
  }
  // 종횡비 보존: x·y 공통 스케일 + 중앙 정렬.
  const spanX = Math.max(1e-6, xr[1] - xr[0]), spanY = Math.max(1e-6, yr[1] - yr[0])
  const s = Math.min((W - 2 * pad) / spanX, (H - 2 * pad) / spanY)
  const ox = (W - spanX * s) / 2, oy = (H - spanY * s) / 2
  const sx = (x: number) => ox + (x - xr[0]) * s
  const sy = (y: number) => H - oy - (y - yr[0]) * s
  const poly = (pts: number[][]) => pts.map(([x, y]) => `${sx(x)},${sy(y)}`).join(' ')
  const factLbl = (f: ReportFact) => (f.identity as { face?: string } | null)?.face
    ? `${(f.identity as { face?: string }).face} · ${fmt(f.value)} ${unit}` : `${fmt(f.value)} ${unit}`
  // 충격 위치가 사실상 한 점에 뭉쳤는지(면-낙하 DOE 등) 감지 → 오독 방지 안내.
  const coincident = facts.length > 1 && facts.every((f) => {
    const p = pos(f), q = pos(facts[0]); return Math.abs(p.x - q.x) < 1e-6 && Math.abs(p.y - q.y) < 1e-6
  })
  const inner = (
    <g>
      {geom?.device_outline && <polygon points={poly(geom.device_outline)} fill="none" stroke="#bbb" strokeWidth={1} />}
      {partFp && (fpSynth
        ? <polygon points={poly(partFp)} fill="none" stroke="#a33" strokeWidth={1} strokeDasharray="3 2" />
        : <polygon points={poly(partFp)} fill="#4ecca355" stroke="#2a9d78" strokeWidth={1} />)}
      {facts.map((f, i) => { const p = pos(f); return (
        <circle key={i} cx={sx(p.x)} cy={sy(p.y)} r={4} fill={heat(norm(f.value))} opacity={0.85}>
          <title>{factLbl(f)}</title>
        </circle>
      )})}
      {worst && (() => { const p = pos(worst); return (
        <g>
          <circle cx={sx(p.x)} cy={sy(p.y)} r={7} fill="none" stroke="#111" strokeWidth={1.5} />
          <text x={Math.min(sx(p.x) + 9, W - 40)} y={Math.max(sy(p.y) - 7, 10)} fontSize="8" fill="#111">{fmt(worst.value)} {unit}</text>
        </g>
      )})()}
      <text x={W / 2} y={H - 3} textAnchor="middle" fontSize="8" fill={fpSynth ? '#a33' : '#999'}>
        {fpSynth
          ? '디바이스 XY · ⚠ 빨간 점선은 어림한 외곽입니다(실측 형상이 아닙니다)'
          : '디바이스 XY · 초록=선택 부품 footprint'}
      </text>
    </g>
  )
  return {
    w: W, h: H, inner,
    note: coincident ? '충격 위치가 모두 같은 좌표에 뭉쳐 있습니다(면 단위 낙하로 보임) — 개별 위치 구분은 리포트 조건에 따라 달라집니다.' : undefined,
  }
}

function serializeSvg(svg: SVGSVGElement): string {
  const clone = svg.cloneNode(true) as SVGSVGElement
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg')
  return new XMLSerializer().serializeToString(clone)
}
function exportSvg(svg: SVGSVGElement, name: string) {
  downloadBlob(new Blob([serializeSvg(svg)], { type: 'image/svg+xml' }), `${name}.svg`)
}
async function exportPng(svg: SVGSVGElement, name: string, scale = 2) {
  const vb = svg.viewBox.baseVal
  const src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(serializeSvg(svg))
  const img = new Image()
  await new Promise<void>((res, rej) => { img.onload = () => res(); img.onerror = () => rej(new Error('svg load')); img.src = src })
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(vb.width * scale); canvas.height = Math.round(vb.height * scale)
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
  canvas.toBlob((b) => { if (b) downloadBlob(b, `${name}.png`) }, 'image/png')
}

/** 캡션+플롯+범례를 하나의 자립 SVG 로 합쳐 그리고, 그 SVG 를 그대로 PNG/SVG 로 내보낸다. */
function MarkerFigure({ plot, caption, vmin, vmax, unit, fileBase }: {
  plot: Plot; caption: string; vmin: number; vmax: number; unit: string; fileBase: string
}) {
  const svgRef = useRef<SVGSVGElement>(null)
  const CAP = 22, GAP = 6, LEG_H = 24
  const totH = CAP + plot.h + GAP + LEG_H
  const legX = Math.max(0, (plot.w - 168) / 2)
  return (
    <div className="space-y-1">
      <svg ref={svgRef} viewBox={`0 0 ${plot.w} ${totH}`}
           className="w-full border border-border rounded"
           style={{ maxWidth: plot.maxWidth ?? plot.w + 40, background: '#fff' }}>
        <rect x={0} y={0} width={plot.w} height={totH} fill="#fff" />
        <text x={plot.w / 2} y={16} textAnchor="middle" fontSize="13" fill="#333" fontWeight="600">{caption}</text>
        <g transform={`translate(0,${CAP})`}>{plot.inner}</g>
        {legendGroup(vmin, vmax, unit, legX, CAP + plot.h + GAP)}
      </svg>
      {plot.note && <p className="text-xs text-muted">{plot.note}</p>}
      <div className="flex gap-1">
        <Button size="sm" variant="ghost" onClick={() => svgRef.current && exportPng(svgRef.current, fileBase)}>
          <Download size={12} /> PNG
        </Button>
        <Button size="sm" variant="ghost" onClick={() => svgRef.current && exportSvg(svgRef.current, fileBase)}>
          <Download size={12} /> SVG
        </Button>
      </div>
    </div>
  )
}

// 3D 구는 three.js 라 처음 열 때만 받는다 — 첫 화면 묶음을 키우지 않는다.
const SphereGlobe3D = lazy(() => import('./SphereGlobe3D'))
// 형상 뷰어도 three.js(+ glb 읽기)라 「형상 보기」 를 누를 때만 받는다.
const CadViewer3D = lazy(() => import('./CadViewer3D'))
const LEGEND_STOPS = Array.from({ length: 12 }, (_, i) => heat(i / 11))

/** 허용값 칸 — 이 브라우저에만 둔다(리포트 · 부품 · 물리량별). 넣은 적이 없으면 기본값(있으면)을 쓴다.
 *  돌려주는 셋째 값은 「기본값을 쓰는 중」 이다(화면에 그렇다고 적는다). */
function useAllowable(key: string, fallback: string): [string, (v: string) => void, boolean] {
  const read = useCallback(() => {
    try { return window.localStorage.getItem(key) } catch { return null }
  }, [key])
  const [stored, setStored] = useState<string | null>(read)
  useEffect(() => { setStored(read()) }, [read])
  const set = (v: string) => {
    setStored(v)
    try { window.localStorage.setItem(key, v) } catch { /* 저장 못 해도 이 화면에는 쓴다 */ }
  }
  return [stored ?? fallback, set, stored == null && fallback !== '']
}

/** 보간 격자 → 그림(data URL) — 경도 -180→180 · 위도 90→-90. 표본이 많으면 칸을 키운다(셈 시간). */
function gridImage(field: Field, nSamples: number, color: (v: number) => string): string {
  const g = lonLatGrid(field, nSamples > 1000 ? 3 : 2)
  const c = document.createElement('canvas')
  c.width = g.w
  c.height = g.h
  const ctx = c.getContext('2d')!
  for (let r = 0; r < g.h; r++) {
    for (let k = 0; k < g.w; k++) {
      ctx.fillStyle = color(g.values[r * g.w + k])
      ctx.fillRect(k, r, 1, 1)
    }
  }
  return c.toDataURL('image/png')
}

/** 개요에 놓는 작은 방향 지도 — 한 파트의 한 물리량을 고르기 없이. 값은 지도 갈래와 같은 조회를 쓴다(누르면 바로 열린다). */
export function WorstMap({ report, partId, metric, onOpen }: { report: Report; partId: number; metric: string; onOpen: () => void }) {
  const q = useQuery({ queryKey: ['report-facts', report.id, partId, metric], queryFn: () => reportQuery(report.id, { part_id: partId, metric, limit: 3000 }) })
  if (q.isLoading) return <div className="grid min-h-48 place-items-center"><Spinner /></div>
  if (q.isError) return <QueryError error={q.error} onRetry={() => q.refetch()} what="방향 지도를 불러오지 못했습니다" />
  const m = METRICS.find((x) => x.v === metric)
  return <DirectionMap facts={q.data?.facts ?? NONE} name={niceName(report.parts?.find((p) => p.part_id === partId)?.name) || `파트 ${partId}`} what={m?.name ?? '값'}
                       unit={m?.unit(reportUnits(report)) ?? ''} onOpen={onOpen} />
}

const NONE: ReportFact[] = []
/** 방향마다의 값 하나 → 작은 방향 지도(리포트 개요 · 캠페인 개요). `limit` 을 주면 넘은 방향에 굵은 테두리를 두른다. */
export function DirectionMap({ facts: fs, name, what, unit, limit, onOpen }: { facts: ReportFact[]; name: string; what: string; unit: string; limit?: number | null; onOpen: () => void }) {
  const [lo, hi] = [Math.min(...fs.map((f) => f.value)), Math.max(...fs.map((f) => f.value))]
  const [box, width] = useWidth(500)
  const color = useCallback((v: number) => heat(hi > lo ? (v - lo) / (hi - lo) : 0.5), [lo, hi])
  const fill = useMemo(() => {
    const samples = fs.map((f) => ({ key: f.case_key, name: '', ...sphereLonLat(f), value: f.value }))
    return samples.length >= 3 ? gridImage(makeField(samples), samples.length, color) : null
  }, [fs, color])
  if (!fs.length) return null
  const worst = fs.reduce((a, f) => (f.value > a.value ? f : a))
  const edge = limit != null && worst.value >= limit ? limit : null
  const plot = spherePlot(fs, (f) => color(f.value), worst, unit, fmtVal, { fill, levelOf: (f) => (edge != null && f.value >= edge ? 'exceed' : null), selectedKey: null, onSelect: onOpen }, Math.max(280, Math.min(width, 560)))
  return (
    <figure ref={box} className="min-w-0">
      <figcaption className="mb-1.5 flex flex-wrap items-baseline justify-between gap-x-3 text-[13px]">
        <span className="font-medium">{name} — 떨어진 방향마다의 {what}</span>
        <button type="button" onClick={onOpen} className="text-primary hover:underline">지도 열기</button>
      </figcaption>
      <svg viewBox={`0 0 ${plot.w} ${plot.h}`} role="img" aria-label={`${name} 의 방향 지도 — 가장 나쁜 방향 ${angName(worst)}, ${fmtVal(worst.value)} ${unit}`} className="w-full rounded-lg border border-border" style={{ background: '#fff' }}>{plot.inner}</svg>
      <p className="mt-1.5 text-xs text-muted">진할수록 큽니다({fmtVal(lo)} ~ {fmtVal(hi)} {unit}). {edge != null && '굵은 테두리는 기준을 넘은 방향입니다. '}점이 계산한 방향이고, 점 사이의 색은 보간한 짐작입니다. 쪽의 이름은 리포트의 것이고 아래 글자가 덱의 축입니다.</p>
    </figure>
  )
}

const LEVEL_LABEL: Record<Level, string> = { exceed: '초과', warn: '경고', ok: '정상' }

/** `part` — 처음 보일 파트(개요의 막대를 눌러 왔을 때). 없으면 응력이 가장 큰 파트. */
export function ReportVisuals({ report, part }: { report: Report; part?: number | null }) {
  const partList = report.parts ?? []
  // 기본 파트를 parts[0](흔히 강체/바닥 파트1, 값이 비거나 0)이 아니라 최악응력 파트로 —
  // 첫 화면이 빈 맵으로 떠 '데이터 없음'으로 오독되는 것 방지(파트1 함정).
  const worstPart = (report.summary as { worst_stress?: { part_id?: number } } | null)?.worst_stress?.part_id
  const [partId, setPartId] = useState<number | ''>(
    part ?? (typeof worstPart === 'number' ? worstPart : partList[0]?.part_id) ?? '')
  const [metric, setMetric] = useState('peak_stress')
  const isSphere = report.kind === 'sphere'
  const [view, setView] = useState<'2d' | '3d'>('2d')
  const [box, width] = useWidth(720)
  const [fillOn, setFillOn] = useState(true)
  const [warnRatio, setWarnRatio] = useState(0.8)
  const [nTop, setNTop] = useState(10)
  const [selected, setSelected] = useState<string | null>(null)
  const [cadOpen, setCadOpen] = useState(false)
  // 응력의 기본 허용값 — 리포트에 연구 전체 항복응력이 있을 때만(부품별 값은 리포트에 없다)
  const yieldStress = Number((report.sim_params as { yield_stress?: unknown } | null)?.yield_stress)
  const stressDefault = metric === 'peak_stress' && Number.isFinite(yieldStress) && yieldStress > 0 ? String(yieldStress) : ''
  const [allowText, setAllowText, allowIsDefault] = useAllowable(`koorm:allow:${report.id}:${partId}:${metric}`, stressDefault)
  const allowNum = Number(allowText)
  const allowable = isSphere && allowText.trim() !== '' && Number.isFinite(allowNum) && allowNum > 0 ? allowNum : null
  const ratioMode = allowable != null

  const facts = useQuery({
    queryKey: ['report-facts', report.id, partId, metric],
    queryFn: () => reportQuery(report.id, { part_id: Number(partId), metric, limit: 3000 }),
    enabled: partId !== '',
  })
  const geom = useQuery<ReportGeometry>({
    queryKey: ['report-geom', report.id],
    queryFn: () => reportGeometry(report.id),
    enabled: report.kind === 'impact',
  })

  const fs = useMemo(() => facts.data?.facts ?? [], [facts.data])
  const samples = useMemo<Sample[]>(
    () => (isSphere ? fs.map((f) => ({ key: f.case_key, name: angName(f), ...sphereLonLat(f), value: f.value })) : []),
    [fs, isSphere])
  // 색은 「보이는 값」 으로 — 허용값이 있으면 허용비(0 부터, 1 이 보이게), 없으면 값의 범위
  const shownOf = useCallback((v: number) => (allowable != null ? v / allowable : v), [allowable])
  const shown = fs.map((f) => shownOf(f.value))
  const lo = ratioMode ? 0 : (shown.length ? Math.min(...shown) : 0)
  const hiRaw = shown.length ? Math.max(...shown) : 1
  const hi = ratioMode ? Math.max(1, hiRaw) : hiRaw
  const colorOfShown = useCallback((v: number) => heat(hi > lo ? (v - lo) / (hi - lo) : 0.5), [lo, hi])
  const levelOfFact = useCallback((f: ReportFact) => levelOf(ratioOf(f.value, allowable), warnRatio), [allowable, warnRatio])
  const field = useMemo(() => (isSphere && fillOn && samples.length >= 3 ? makeField(samples) : null),
                        [isSphere, fillOn, samples])
  const fillHref = useMemo(() => (field && view === '2d'
    ? gridImage(field, samples.length, (v) => colorOfShown(shownOf(v))) : null),
    [field, view, samples.length, colorOfShown, shownOf])
  const top = useMemo(() => topN(samples, nTop), [samples, nTop])
  const globePoints = useMemo<GlobePoint[]>(() => samples.map((s) => {
    const r = ratioOf(s.value, allowable)
    return { key: s.key, name: s.name, lon: s.lon, lat: s.lat, shown: r ?? s.value,
             level: levelOf(r, warnRatio), label: `${s.name} · ${fmtVal(s.value)}` }
  }), [samples, allowable, warnRatio])

  if (report.kind === 'deep') {
    return <p className="text-[13px] text-muted">단건 심층 리포트는 방향 · 위치가 없습니다. 원본 리포트의 그림을 보십시오.</p>
  }

  const norm = (v: number) => (hi > lo ? (v - lo) / (hi - lo) : 0.5)
  const worst = fs.reduce<ReportFact | null>((a, f) => (!a || f.value > a.value ? f : a), null)
  const m = METRICS.find((x) => x.v === metric)!
  const unit = m.unit(reportUnits(report)), what = withUnit(m.name, unit)
  const partName = niceName(partList.find((p) => p.part_id === Number(partId))?.name) || `파트 ${partId}`
  const legendUnit = ratioMode ? '허용비(1 = 허용값)' : what
  const caption = `${partName} · ${ratioMode ? `허용비(허용값 ${fmtVal(allowable as number)} ${unit})` : what}`
    + (field ? ' · 보간 채움(추정)' : '')
  const fileBase = `${report.kind}_${partName}_${metric}`.replace(/[^\w.-]+/g, '_')
  const levels = ratioMode ? samples.map((s) => levelOf(ratioOf(s.value, allowable), warnRatio)) : []
  const nExceed = levels.filter((l) => l === 'exceed').length
  const nWarn = levels.filter((l) => l === 'warn').length

  const plot: Plot | null = !fs.length ? null
    : isSphere ? spherePlot(fs, (f) => colorOfShown(shownOf(f.value)), worst, unit, fmtVal,
                            { fill: fillHref, levelOf: levelOfFact, selectedKey: selected, onSelect: setSelected }, Math.max(300, Math.min(width, 720)))
    : devicePlot(fs, norm, worst, unit, fmtVal, geom.data, Number(partId))

  const topTable = isSphere && top.length > 0 && (
    <div className="min-w-0">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">가장 나쁜 방향</h3>
        <div className="w-24"><Select value={String(nTop)} onChange={(e) => setNTop(Number(e.target.value))} aria-label="보일 방향의 수" className="h-7 text-xs">{[5, 10, 20, 50].map((n) => <option key={n} value={n}>{n}개</option>)}</Select></div>
      </div>
      <div className="max-h-[520px] overflow-auto rounded-lg border border-border">
        <table aria-label="가장 나쁜 방향" className="w-full text-[13px]">
          <thead className="sticky top-0 bg-surface text-left text-xs text-muted">
            <tr className="border-b border-border">
              <th className="py-1.5 pl-3 pr-2 font-normal">방향</th>
              <th className="px-2 text-right font-normal">{what}</th>
              {ratioMode && <th className="px-2 text-right font-normal">허용비</th>}
              {ratioMode && <th className="px-2 pr-3 font-normal">판정</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {top.map((s) => {
              const r = ratioOf(s.value, allowable), lv = levelOf(r, warnRatio)
              return (
                <tr key={s.key} onClick={() => setSelected(s.key)} aria-selected={selected === s.key} className={cn('cursor-pointer hover:bg-soft', selected === s.key && 'bg-primary/10')}>
                  <td className="py-1.5 pl-3 pr-2">
                    <button type="button" className="text-left" onClick={() => setSelected(s.key)}>
                      <span className="block font-medium">{s.name}</span>
                      <span className="block text-xs text-muted">{wayOf(s.lon, s.lat)}</span>
                    </button>
                  </td>
                  <td className="px-2 text-right align-top tabular-nums leading-7">{fmtVal(s.value)}</td>
                  {/* 셋째 자리까지 — 둘째 자리 반올림은 0.7986 을 「0.80 · 정상」 처럼 경계와 같아 보이게 한다 */}
                  {ratioMode && <td className="px-2 text-right align-top tabular-nums leading-7">{r != null ? r.toFixed(3) : '–'}</td>}
                  {ratioMode && <td className="px-2 pr-3 align-top leading-7">{lv ? LEVEL_LABEL[lv] : '–'}</td>}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )

  return (
    <div className="space-y-3 text-[13px]">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {/* 공용 Select 는 w-full 이라 폭은 감싼 상자로 준다 */}
        <div className="w-56 max-w-full">
          <Select value={String(partId)} onChange={(e) => setPartId(e.target.value === '' ? '' : Number(e.target.value))} aria-label="보는 파트" className="h-8 text-[13px]">
            {partList.map((p) => <option key={p.part_id} value={p.part_id}>{niceName(p.name) || `파트 ${p.part_id}`}</option>)}
          </Select>
        </div>
        <div className="w-36">
          <Select value={metric} onChange={(e) => setMetric(e.target.value)} aria-label="보는 물리량" className="h-8 text-[13px]">
            {METRICS.map((x) => <option key={x.v} value={x.v}>{x.name}</option>)}
          </Select>
        </div>
        {isSphere && (
          <div className="flex rounded-lg bg-fg/[0.06] p-0.5" role="group" aria-label="지도의 꼴">
            {(['2d', '3d'] as const).map((v) => (
              <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)} className={cn('rounded-md px-2.5 py-1', view === v ? 'bg-surface font-medium shadow-sm dark:bg-soft' : 'text-muted hover:text-fg')}>{v === '2d' ? '평면' : '구'}</button>
            ))}
          </div>
        )}
        {isSphere && <label className="flex items-center gap-1.5"><input type="checkbox" checked={fillOn} onChange={(e) => setFillOn(e.target.checked)} /> 표본 사이 채우기</label>}
        {worst && <span className="text-muted">최댓값 <b className="font-semibold text-fg">{fmtVal(worst.value)} {unit}</b> · {factLabel(worst)}{identityWay(worst.identity) ? ` · ${identityWay(worst.identity)}` : ''}</span>}
      </div>

      {isSphere && (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
          <label className="flex items-center gap-2">허용값
            <span className="w-24"><Input type="number" value={allowText} placeholder="없음" onChange={(e) => setAllowText(e.target.value)} className="h-8 text-[13px]" /></span>
            <span className="text-muted">{unit}</span>
          </label>
          {ratioMode && (
            <label className="flex items-center gap-2">이 비율부터 경고
              <span className="w-20"><Input type="number" step="0.05" min="0.1" max="0.99" value={warnRatio} onChange={(e) => { const v = Number(e.target.value); if (v > 0 && v < 1) setWarnRatio(v) }} className="h-8 text-[13px]" /></span>
            </label>
          )}
          {fs.length > 0 && (ratioMode
            ? <span>초과 <b>{nExceed}</b> · 경고 <b>{nWarn}</b> / 방향 {samples.length}개</span>
            : <span className="text-muted">재질의 허용값을 넣으면 어느 방향이 넘는지 가려 보입니다.</span>)}
          {allowIsDefault && <span className="basis-full text-xs text-warning">허용값은 리포트의 기본값입니다 — 연구 전체의 항복 응력 하나라 파트별 값이 아닙니다. 바꾼 값은 이 브라우저에만 남습니다.</span>}
        </div>
      )}

      {report.kind === 'impact' && geom.isError && (
        <QueryError error={geom.error} onRetry={() => geom.refetch()} what="기기 외곽을 불러오지 못했습니다 — 외곽선 없이 그립니다" />
      )}
      {facts.isLoading || (report.kind === 'impact' && geom.isLoading) ? <Spinner />
        : facts.isError ? <QueryError error={facts.error} onRetry={() => facts.refetch()} what="값을 불러오지 못했습니다" />
        : !plot ? <p className="text-muted">이 파트에는 {m.name} 값이 없습니다.</p> : (
        <div className={cn('grid items-start gap-5', isSphere && 'xl:grid-cols-[minmax(0,2.2fr)_minmax(260px,1fr)]')}>
          <div ref={box} className="min-w-0 space-y-1">
            {isSphere && view === '3d' ? (
              <Suspense fallback={<Spinner />}>
                <SphereGlobe3D points={globePoints} field={field} fieldToShown={shownOf} colorOf={colorOfShown}
                               selectedKey={selected} onSelect={setSelected} caption={caption}
                               legend={{ lo: fmtVal(lo), hi: fmtVal(hi), unit: legendUnit, colors: LEGEND_STOPS }}
                               fileBase={fileBase} />
              </Suspense>
            ) : (
              <MarkerFigure plot={plot} caption={caption} vmin={lo} vmax={hi} unit={legendUnit} fileBase={fileBase} />
            )}
            {facts.data?.truncated && <p className="text-xs text-warning">값이 많아 {fs.length}건만 그렸습니다(색의 범위가 치우칠 수 있습니다). 파트나 물리량으로 좁혀 보십시오.</p>}
            {isSphere && view === '3d' && field && <p className="text-xs text-muted">면의 색은 표본 사이 보간(추정)입니다 — 판정 · 순위 · 최악은 표본 값으로 합니다.</p>}
          </div>
          {topTable}
        </div>
      )}

      {isSphere && selected && (
        <div className="flex flex-wrap items-center gap-2">
          <span>고른 방향 <b>{samples.find((s) => s.key === selected)?.name ?? selected}</b></span>
          {report.cad ? (
            <Button size="sm" variant="outline" onClick={() => setCadOpen((v) => !v)}>{cadOpen ? '형상 닫기' : '형상 보기'}</Button>
          ) : (
            <span className="text-muted">형상 묶음이 없습니다 — 「자료 · 설정」 의 「CAD 묶음 붙이기」 로 StepForge fe_cad 묶음(zip)을 붙이면 여기서 엽니다.</span>
          )}
        </div>
      )}
      {isSphere && selected && cadOpen && report.cad && (
        <Suspense fallback={<Spinner />}>
          <CadViewer3D reportId={report.id} sessionId={report.session_id} cad={report.cad} caseKey={selected}
                       caseName={samples.find((s) => s.key === selected)?.name ?? selected}
                       metric={metric} metricLabel={what} highlightPid={partId === '' ? null : Number(partId)}
                       colorOf={heat} fmt={fmtVal} legendColors={LEGEND_STOPS} onClose={() => setCadOpen(false)} />
        </Suspense>
      )}
    </div>
  )
}
