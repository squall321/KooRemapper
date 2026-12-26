// 부착 검토의 묶일 자리 견주기 — 원본과 안마다 기준 면 위에 놓인 절점 수 · 간격 · 겹친 넓이를 표로, 잃은 절점의 자리를 같은 축척의 그림으로 보인다
import { useMemo, useState, type PointerEvent } from 'react'
import type { AttachmentCandidate, TiedCounts, TiedDrawing, TiedFaces } from '@/shared/api/attachment'
import { cn } from '@/shared/lib/cn'
import { Badge } from '@/shared/ui/ui'

const W = 300, H = 190          // 그림 한 장의 칸(viewBox)
const NODE_ROWS = 40            // 절점 표에 싣는 줄

const mm = (n: number) => String(Number(n.toPrecision(3)))
/** 「X +0.5 · Y −1」 — 0 인 축은 뺀다. */
export const shiftText = (v: number[] | null) =>
  (v ?? []).flatMap((n, i) => (n ? [`${'XYZ'[i]} ${n > 0 ? '+' : '−'}${Number(Math.abs(n).toPrecision(6))}`] : [])).join(' · ')
const place = (gap: number | null | undefined) => (gap === 0 ? '면 위' : gap == null ? '가까운 면 없음' : `${mm(gap)} mm 벗어남`)

type Numbers = { nodes: number; tied: number; lost: number | null; gap: number | null; area: number | null; share: number }
type Row = { key: string; label: string; numbers: Numbers | null; drawing?: TiedDrawing | null; reason?: string | null; built?: boolean }
const numbers = (c: TiedCounts): Numbers =>
  ({ nodes: c.nodes, tied: c.tied, lost: c.lost, gap: c.max_gap_mm, area: c.overlap_mm2, share: c.overlap_mm2 / c.footprint_mm2 })

/** 원본 · 지은 안 · 아직 짓지 않고 미리 센 자리를 한 표의 줄로. 이미 지은 이동은 미리 센 줄에서 뺀다. */
function rowsOf(data: TiedFaces, candidates: AttachmentCandidate[]): Row[] {
  if (!data.source) return []
  const name = new Map(candidates.map((c) => [c.session_id, c.label]))
  const rows: Row[] = [{ key: 'source', label: '원본(앞 덱)', numbers: numbers(data.source.counts), drawing: data.source.drawing }]
  for (const d of data.decks) rows.push({ key: d.session_id, label: name.get(d.session_id) ?? d.session_id, numbers: d.counts && numbers(d.counts), drawing: d.drawing, reason: d.reason, built: true })
  const p = data.preview
  const built = (offset: number[]) => candidates.some((c) => c.moves.some((m) => m.pid === data.pid && m.leader === p?.leader && offset.every((v, i) => Math.abs(v - m.offset_mm[i]) < 1e-9)))
  if (p?.counts && !built([0, 0, 0])) rows.push({ key: 'follow', label: `미리 셈 — PID ${p.leader} 따라 옮기면`, numbers: numbers(p.counts) })
  if (p?.suggestion && !built(p.suggestion.offset_mm)) {
    const { offset_mm, outside, max_gap_mm } = p.suggestion, nodes = data.source.counts.nodes
    rows.push({ key: 'better', label: `미리 셈 — ${p.leader ? `PID ${p.leader} 따라간 뒤 ` : ''}${shiftText(offset_mm)} mm`, numbers: { nodes, tied: nodes - outside, lost: null, gap: max_gap_mm, area: null, share: 0 } })
  }
  return rows
}

/** 지은 안 가운데 벗어난 절점이 가장 적은 것(같으면 간격이 작은 것). 갈리지 않으면 없다. */
function bestOf(rows: Row[]): string | null {
  const built = rows.flatMap((r) => (r.built && r.numbers ? [{ key: r.key, out: r.numbers.nodes - r.numbers.tied, gap: r.numbers.gap ?? Infinity }] : [])).sort((a, b) => a.out - b.out || a.gap - b.gap)
  return built.length > 1 && (built[0].out < built[1].out || built[0].gap < built[1].gap - 1e-3) ? built[0].key : null
}

function against(n: Numbers, source: Numbers): string {
  if (n.lost) return `${n.lost}개 잃음`
  return n.tied === source.tied ? '같음' : n.tied > source.tied ? `${n.tied - source.tied}개 더 묶임` : `${source.tied - n.tied}개 적음`
}

function CountTable({ rows, best }: { rows: Row[]; best: string | null }) {
  const source = rows[0].numbers!
  return (
    <div className="w-0 min-w-full overflow-x-auto">
      <table className="w-full min-w-[26rem] text-[11px]" aria-label="안마다 묶일 자리">
        <thead><tr className="text-left text-muted">{['안', '묶일 자리의 절점', '원본과 견줌', '가장 먼 간격', '겹친 넓이'].map((h) => <th key={h} className="pr-2 font-normal">{h}</th>)}</tr></thead>
        <tbody>
          {rows.map(({ key, label, numbers: n, reason }) => (
            <tr key={key} className="border-t border-border/50 align-top">
              <th scope="row" className="py-1 pr-2 text-left font-medium">{label}{key === best && <Badge tone="succeeded" className="ml-1">벗어난 절점이 가장 적음</Badge>}</th>
              {!n ? <td colSpan={4} className="py-1 text-muted">재지 못했습니다 — {reason}</td> : (
                <>
                  <td className="py-1 pr-2 tabular-nums">
                    <b>{n.tied}</b> / {n.nodes}
                    <div className="mt-0.5 h-1.5 w-20 rounded-full bg-primary/15" aria-hidden><div className="h-full rounded-full bg-primary" style={{ width: `${(100 * n.tied) / n.nodes}%` }} /></div>
                  </td>
                  <td className={cn('py-1 pr-2', n.lost ? 'font-medium text-danger' : key === 'source' && 'text-muted')}>{key === 'source' ? '—' : against(n, source)}</td>
                  <td className="py-1 pr-2 tabular-nums">{n.gap === null ? '가까운 면 없음' : `${mm(n.gap)} mm`}</td>
                  <td className="py-1 tabular-nums">{n.area === null ? '—' : `${mm(n.area)} mm² (${Math.round(100 * n.share)}%)`}</td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

type Place = (x: number, y: number) => [number, number]
/** 모든 그림이 함께 쓰는 자리 — 절점을 다 담고 가로세로 비를 지킨다(위가 +Y). */
function projection(drawings: TiedDrawing[]): Place {
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity
  for (const d of drawings) for (const [, x, y] of d.nodes) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y) }
  const k = Math.min((W - 40) / (x1 - x0 || 1), (H - 40) / (y1 - y0 || 1))
  return (x, y) => [W / 2 + (x - (x0 + x1) / 2) * k, H / 2 - (y - (y0 + y1) / 2) * k]
}

type Gaps = Map<number, number | null>
/** 원본에서는 묶일 자리였는데 이 안에서 벗어난 절점. */
const lost = (nid: number, gap: number | null | undefined, source: Gaps) => gap !== 0 && source.get(nid) === 0

function PositionMap({ label, drawing, source, at, nid, pick }: { label: string; drawing: TiedDrawing; source: Gaps; at: Place; nid: number | null; pick: (nid: number) => void }) {
  const r = drawing.nodes.length > 400 ? 1.5 : drawing.nodes.length > 100 ? 2.5 : 4
  const art = useMemo(() => {
    const loops = (ls: number[][][]) => ls.map((l) => `M${l.map(([x, y]) => at(x, y).map((v) => v.toFixed(1)).join(' ')).join('L')}Z`).join('')
    const spots = drawing.nodes.map(([n, x, y, gap]) => ({ n, p: at(x, y), on: gap === 0, lost: lost(n, gap, source) }))
    const crosses = (ss: typeof spots) => ss.map(({ p: [x, y] }) => `M${x - r} ${y - r}l${2 * r} ${2 * r}M${x + r} ${y - r}l${-2 * r} ${2 * r}`).join('')
    const gone = spots.filter((s) => s.lost), away = spots.filter((s) => !s.on && !s.lost)
    return { faces: loops(drawing.faces), own: loops(drawing.own), spots, on: spots.filter((s) => s.on).map((s) => `M${s.p.join(' ')}h0`).join(''),
             lost: gone.length, out: gone.length + away.length, gone: crosses(gone), away: crosses(away) }
  }, [drawing, source, at, r])
  const near = (e: PointerEvent<SVGSVGElement>) => {
    const b = e.currentTarget.getBoundingClientRect(), x = ((e.clientX - b.left) * W) / b.width, y = ((e.clientY - b.top) * H) / b.height
    let best = art.spots[0], far = Infinity
    for (const s of art.spots) { const d = Math.hypot(s.p[0] - x, s.p[1] - y); if (d < far) { best = s; far = d } }
    if (far < 24) pick(best.n)
  }
  const seen = art.spots.find((s) => s.n === nid)
  return (
    <figure className="min-w-0 rounded border border-border bg-bg">
      <figcaption className="flex justify-between gap-2 px-2 py-1"><span className="truncate" title={label}>{label}</span><span className={cn('shrink-0 tabular-nums', art.lost ? 'font-medium text-danger' : 'text-muted')}>{art.lost ? `잃음 ${art.lost}` : `벗어남 ${art.out}`}</span></figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${label} — 절점 ${art.spots.length}개 가운데 ${art.out}개가 기준 면을 벗어남(잃음 ${art.lost}개)`} className="block w-full" onPointerMove={near} onPointerDown={near}>
        <path d={art.faces} fillRule="evenodd" className="fill-muted/15 stroke-muted/60" />
        <path d={art.own} className="fill-none stroke-fg" strokeWidth={1.5} />
        <path d={art.on} className="stroke-bg" strokeWidth={2 * r + 3} strokeLinecap="round" />
        <path d={art.on} className="stroke-primary" strokeWidth={2 * r} strokeLinecap="round" />
        <path d={art.away} className="fill-none stroke-muted" strokeWidth={r / 2} strokeLinecap="round" />
        <path d={art.gone} className="fill-none stroke-bg" strokeWidth={r + 2} strokeLinecap="round" />
        <path d={art.gone} className="fill-none stroke-danger" strokeWidth={r * 0.6} strokeLinecap="round" />
        {seen && <circle cx={seen.p[0]} cy={seen.p[1]} r={r + 5} className="fill-none stroke-fg" strokeWidth={2} />}
      </svg>
    </figure>
  )
}

function Maps({ rows }: { rows: (Row & { drawing: TiedDrawing })[] }) {
  const [nid, setNid] = useState<number | null>(null)
  const at = useMemo(() => projection(rows.map((r) => r.drawing)), [rows])
  const gaps = useMemo(() => rows.map((r): Gaps => new Map(r.drawing.nodes.map(([n, , , gap]) => [n, gap]))), [rows])
  const source = gaps[0]                 // 첫 줄은 원본이다(절점이 아주 많아 그림이 없으면 안의 그림도 없다)
  const away = useMemo(() => {
    const gone = (n: number) => gaps.some((g) => lost(n, g.get(n), source))
    return [...new Set(gaps.flatMap((g) => [...g].filter(([, gap]) => gap !== 0).map(([n]) => n)))].sort((a, b) => Number(gone(b)) - Number(gone(a)) || a - b)
  }, [gaps, source])
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-x-3 text-muted">
        <span>위에서 본 자리(X → · Y ↑)</span>
        <span><span className="mr-1 inline-block h-2 w-2 rounded-full bg-primary" aria-hidden />묶일 자리의 절점</span>
        <span><span className="mr-1 font-bold text-danger" aria-hidden>✕</span>잃은 절점(원본에서는 묶일 자리)</span>
        <span><span className="mr-1" aria-hidden>✕</span>원본에서도 벗어난 절점</span>
        <span>회색 — 기준 면 · 굵은 선 — 옮길 부품의 면</span>
      </div>
      <div className="grid gap-2 [grid-template-columns:repeat(auto-fit,minmax(min(100%,11rem),1fr))]">
        {rows.map((r) => <PositionMap key={r.key} label={r.label} drawing={r.drawing} source={source} at={at} nid={nid} pick={setNid} />)}
      </div>
      <div role="status" className="min-h-[2.5em]">
        {nid === null ? <span className="text-muted">그림의 절점을 가리키면 안마다 그 절점이 놓이는 자리가 여기 나옵니다.</span>
          : <><b>절점 {nid}</b> — {rows.map((r, i) => `${r.label} ${place(gaps[i].get(nid))}`).join(' / ')}</>}
      </div>
      {away.length > 0 && (
        <details>
          <summary className="cursor-pointer">벗어난 절점마다 보기({away.length}개)</summary>
          <div className="mt-1 max-h-60 w-0 min-w-full overflow-auto">
            <table className="w-full text-[11px]" aria-label="벗어난 절점">
              <thead><tr className="text-left text-muted"><th className="pr-2 font-normal">절점</th>{rows.map((r) => <th key={r.key} className="pr-2 font-normal">{r.label}</th>)}</tr></thead>
              <tbody>
                {away.slice(0, NODE_ROWS).map((n) => (
                  <tr key={n} className={cn('border-t border-border/50', n === nid && 'bg-primary/10')}>
                    <th scope="row" className="pr-2 text-left font-normal"><button type="button" aria-pressed={n === nid} onClick={() => setNid(n)} className="mono text-primary hover:underline">{n}</button></th>
                    {rows.map((r, i) => <td key={r.key} className={cn('pr-2 tabular-nums', lost(n, gaps[i].get(n), source) ? 'font-medium text-danger' : 'text-muted')}>{place(gaps[i].get(n))}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
            {away.length > NODE_ROWS && <div className="text-muted">잃은 절점부터 {NODE_ROWS}개만 보입니다.</div>}
          </div>
        </details>
      )}
    </div>
  )
}

export function TiedComparison({ data, candidates }: { data: TiedFaces; candidates: AttachmentCandidate[] }) {
  const rows = useMemo(() => rowsOf(data, candidates), [data, candidates])
  const drawn = useMemo(() => rows.filter((r): r is Row & { drawing: TiedDrawing } => !!r.drawing), [rows])
  return (
    <div className="space-y-2">
      {data.tie && <div>PID {data.tie.slave} 의 면이 PID {data.tie.masters.join(' · ')} 위에 묶이는 자리입니다 <span className="text-muted">({data.tie.type})</span></div>}
      {data.reason && <div className="text-warning">묶일 자리를 재지 못했습니다 — {data.reason}</div>}
      {data.notes.map((n) => <div key={n} className="text-muted">{n}</div>)}
      {rows.length > 0 && <CountTable rows={rows} best={bestOf(rows)} />}
      {data.preview?.reason && <div className="text-muted">{data.preview.reason}</div>}
      {drawn.length > 0 && <Maps rows={drawn} />}
      {rows.length > 0 && <div className="text-muted">덱의 기하에서 센 수입니다. 묶이는 거리는 면의 짧은 대각선의 {Math.round(100 * data.tie_ratio)}% 로 보았습니다. 실제로 묶였는지는 해석 로그에서 확인하십시오.</div>}
    </div>
  )
}
