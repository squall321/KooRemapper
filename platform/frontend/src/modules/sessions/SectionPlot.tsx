// 3D 뷰어 옆 2D 단면 칸 — 두 덱의 단면선(평면 좌표)을 파트 색으로 겹쳐 그린다(두 번째 덱은 점선) · 고른 부품에 맞춰 확대 · 등축
import { useMemo } from 'react'
import { bounds2D } from './meshView'

export interface PlotLayer { key: string; label: string; segs: Map<number, Float32Array>; colorOf: (pid: number) => string; dashed: boolean }

interface Props {
  layers: PlotLayer[]
  focus: { key: string; pid: number }[]      // 고른 부품(덱마다) — 굵게, 나머지는 흐리게
  fit: 'focus' | 'all'
  axisLabels: [string, string]
  width?: number
  height?: number
}

const PAD = 28

export function SectionPlot({ layers, focus, fit, axisLabels, width = 560, height = 420 }: Props) {
  const isFocus = (key: string, pid: number) => focus.some((f) => f.key === key && f.pid === pid)
  const box = useMemo(() => {
    const pick = (onlyFocus: boolean) => layers.flatMap((l) => [...l.segs].filter(([pid]) => !onlyFocus || isFocus(l.key, pid)).map(([, s]) => s))
    const b = (fit === 'focus' && focus.length ? bounds2D(pick(true)) : null) ?? bounds2D(pick(false))
    return b
  }, [layers, focus, fit]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!box) {
    return (
      <div className="flex items-center justify-center text-xs text-muted border border-border rounded" style={{ height }}>
        이 평면에는 단면이 없습니다 — 막대를 옮기거나 방향을 바꾸십시오
      </div>
    )
  }
  // 등축 — 단면의 참모양(두께 비)이 보이게. 얇은 층은 고른 부품에 맞춰 확대해 본다
  let [u0, v0, u1, v1] = box
  const du = Math.max(u1 - u0, 1e-9), dv = Math.max(v1 - v0, 1e-9)
  const pad = 0.06
  u0 -= du * pad; u1 += du * pad; v0 -= dv * pad; v1 += dv * pad
  const s = Math.min((width - 2 * PAD) / (u1 - u0), (height - 2 * PAD) / (v1 - v0))
  const ox = PAD + ((width - 2 * PAD) - s * (u1 - u0)) / 2, oy = PAD + ((height - 2 * PAD) - s * (v1 - v0)) / 2
  const X = (u: number) => (ox + (u - u0) * s).toFixed(1)
  const Y = (v: number) => (height - oy - (v - v0) * s).toFixed(1)
  const span = (u1 - u0) / 1.12
  const tick = Math.pow(10, Math.floor(Math.log10(span / 2 || 1)))

  return (
    <svg width="100%" viewBox={`0 0 ${width} ${height}`} className="border border-border rounded bg-white" style={{ maxWidth: width }}>
      {layers.map((l) => [...l.segs].map(([pid, seg]) => {
        let d = ''
        for (let i = 0; i < seg.length; i += 4) d += `M${X(seg[i])} ${Y(seg[i + 1])}L${X(seg[i + 2])} ${Y(seg[i + 3])}`
        const f = isFocus(l.key, pid)
        return <path key={`${l.key}:${pid}`} d={d} fill="none" stroke={l.colorOf(pid)} strokeWidth={f ? 2.2 : 1.1}
                     strokeOpacity={focus.length && !f ? 0.35 : 1} strokeDasharray={l.dashed ? '5 3' : undefined} />
      }))}
      <line x1={PAD} y1={height - 10} x2={PAD + tick * s} y2={height - 10} stroke="#444" strokeWidth={2} />
      <text x={PAD + tick * s + 6} y={height - 6} fontSize={11} fill="#444">{tick.toPrecision(1)} (덱 단위)</text>
      <text x={width - PAD} y={height - 6} fontSize={11} fill="#666" textAnchor="end">→ {axisLabels[0]}</text>
      <text x={8} y={16} fontSize={11} fill="#666">↑ {axisLabels[1]}</text>
      {layers.map((l, i) => (
        <text key={l.key} x={width - PAD} y={16 + i * 14} fontSize={11} fill="#444" textAnchor="end">
          {l.dashed ? '- - ' : '── '}{l.label}
        </text>
      ))}
    </svg>
  )
}
