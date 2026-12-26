// K파일 3D 뷰어 페이지 — 표면 보기 · 부품 찾기(사전 + LLM) → 그 부품 단면을 방향만 골라 넘겨 보기 · 다른 과제 덱과 겹쳐 단면 비교
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowLeft, ChevronLeft, ChevronRight, Crosshair, Download, Eye, EyeOff, Pause, Play, Scissors, Search } from 'lucide-react'
import {
  getSession, getSurfaceMesh, getSurfaceMeshBin, listFiles, searchParts, sectionCompare,
} from '@/shared/api/endpoints'
import type { DeckRef, PartSearch, SessionFile, SurfaceMesh, SurfPart } from '@/shared/api/types'
import { errorMessage } from '@/shared/api/client'
import { Badge, Button, Card, CardBody, CardHeader, Input, Select, Spinner } from '@/shared/ui/ui'
import { fmtBytes } from '@/shared/lib/cn'
import { SessionPicker } from './SessionPicker'
import { usePageTitle } from '@/shared/lib/title'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import MeshViewer3D, { type SectionLines, type ViewLayer } from './MeshViewer3D'
import { SectionPlot, type PlotLayer } from './SectionPlot'
import {
  AXES, centerOf, dot, extentAlong, norm3, parseKrsm, planeBasis, sectionSegments, sliceStops, toPlane2D, type Krsm, type Plane, type Vec3,
} from './meshView'
import { QueryError } from '@/shared/components/QueryError'
import { BlobImg } from '@/shared/components/BlobImg'
import { downloadBlob, svgFileName } from '@/shared/lib/download'

type Dir = 'x' | 'y' | 'z' | 'view'
const STEPS = 40
const NONE = new Set<number>()
// 파트 색 — PID 로 정해지는 색(두 덱의 같은 PID 는 같은 색). three 의 setStyle 은 쉼표 꼴 hsl 만 읽는다
const colorOf = (pid: number) => `hsl(${((pid * 137.508) % 360).toFixed(1)}, 55%, 55%)`

interface Deck { summary: SurfaceMesh; krsm: Krsm }

async function loadDeck(ref: DeckRef, opts: { mode?: 'auto' | 'parts'; pids?: number[] } = {}): Promise<Deck> {
  const summary = await getSurfaceMesh(ref.session_id, ref.file_id, opts)
  return { summary, krsm: parseKrsm(await getSurfaceMeshBin(summary.bin_url)) }
}

const httpStatus = (e: unknown) => (e as { response?: { status?: number } } | null)?.response?.status

/**
 * 덱 표면 — 세 갈래.
 * ① 보통: 파트별 경계면(또는 서버가 넘긴 겉면) 한 겹.
 * ② 겉면만 받은 덱: 고른 부품만 파트별 경계면으로 따로 받아(자세한 겹) 그 부품 단면이 층까지 보이게.
 * ③ 겉면도 상한을 넘는 덱(413): 고른 부품들만 받아 그것을 바탕 겹으로 — 파트 목록은 파일 메타(파트 표)에서 온다.
 */
function useDeck(ref: DeckRef | null, focusPid: number | null, picks: number[]) {
  const whole = useQuery<Deck>({
    queryKey: ['surface', ref?.session_id, ref?.file_id], queryFn: () => loadDeck(ref!),
    enabled: !!ref, staleTime: Infinity, gcTime: 120_000, retry: false,
  })
  const tooBig = whole.isError && httpStatus(whole.error) === 413
  const sel = tooBig ? [...picks].sort((x, y) => x - y) : []
  const picked = useQuery<Deck>({
    queryKey: ['surface-picks', ref?.session_id, ref?.file_id, sel.join(',')],
    queryFn: () => loadDeck(ref!, { mode: 'parts', pids: sel }),
    enabled: tooBig && sel.length > 0, staleTime: Infinity, gcTime: 120_000, retry: false,
  })
  const needDetail = !!ref && !tooBig && whole.data?.summary.mode_used === 'outer' && focusPid != null
  const detail = useQuery<Deck>({
    queryKey: ['surface-detail', ref?.session_id, ref?.file_id, focusPid],
    queryFn: () => loadDeck(ref!, { mode: 'parts', pids: [focusPid!] }),
    enabled: needDetail, staleTime: Infinity, gcTime: 120_000, retry: false,
  })
  return { base: tooBig ? picked : whole, whole, tooBig, detail: needDetail ? detail : undefined }
}

function rangesOf(d: Deck, pid: number | null): SurfPart[] {
  return d.summary.parts.filter((p) => p.triangle_count > 0 && (pid == null || p.pid === pid))
}

/** 한 덱의 단면선(덱 좌표) — 자세히 받은 부품은 그 겹으로, 나머지는 바탕 겹으로. 숨긴 파트는 자르지 않는다. */
function deckSections(base: Deck, detail: Deck | undefined, hidden: Set<number>, plane: Plane): Map<number, Float32Array> {
  const own = new Set(detail?.summary.parts.map((p) => p.pid) ?? [])
  const out = sectionSegments(base.krsm, base.summary.parts.filter((p) => !hidden.has(p.pid) && !own.has(p.pid)), plane)
  if (detail) for (const [pid, s] of sectionSegments(detail.krsm, detail.summary.parts.filter((p) => !hidden.has(p.pid)), plane)) out.set(pid, s)
  return out
}

function isDeck(f: SessionFile): boolean {
  const m = f.meta ?? {}
  return typeof m.nodes === 'number' && typeof m.elements === 'number' && m.elements > 0
}

export function MeshViewerPage() {
  const { id = '', fid = '' } = useParams()
  const A: DeckRef = useMemo(() => ({ session_id: id, file_id: Number(fid) }), [id, fid])
  const session = useQuery({ queryKey: ['session', id], queryFn: () => getSession(id) })
  const fileA = session.data?.files?.find((f) => f.id === A.file_id)
  usePageTitle(`${fileA?.filename ?? `파일 ${fid}`} — 3D`)

  const [focusA, setFocusA] = useState<number | null>(null)
  const [focusB, setFocusB] = useState<number | null>(null)
  const [B, setB] = useState<DeckRef | null>(null)
  const [picksA, setPicksA] = useState<number[]>([])
  // 주소의 ?part=<PID>(개요의 「3D에서 보기」) — 덱을 받으면 한 번 그 부품을 짚는다
  const [sp] = useSearchParams()
  const asked = useRef(Number(sp.get('part')) || null)
  const a = useDeck(A, focusA, picksA)
  const b = useDeck(B, focusB, focusB != null ? [focusB] : [])
  const [hiddenA, setHiddenA] = useState<Set<number>>(new Set())
  const [xray, setXray] = useState(false)
  const [frame, setFrame] = useState(0)
  const [picked, setPicked] = useState<{ key: string; pid: number; elem: number | null } | null>(null)
  const viewDir = useRef<Vec3>([0, 1, 0])

  // 단면 — 방향 · 막대 · 자동 넘김
  const [cutOn, setCutOn] = useState(false)
  const [dir, setDir] = useState<Dir>('z')
  const [viewN, setViewN] = useState<Vec3>([0, 0, 1])
  const [stop, setStop] = useState(Math.floor(STEPS / 2))
  const [playing, setPlaying] = useState(false)
  const [fit, setFit] = useState<'focus' | 'all'>('focus')
  const [align, setAlign] = useState(true)
  const [showB, setShowB] = useState(true)
  const n: Vec3 = dir === 'view' ? viewN : AXES[dir]

  // 막대 범위 — 고른 부품이 그 방향으로 걸친 범위(없으면 덱 전체)
  const aDeckForFocus = a.detail?.data ?? a.base.data
  const range = useMemo(() => {
    if (!aDeckForFocus) return null
    const ranges = rangesOf(aDeckForFocus, focusA)
    return extentAlong(aDeckForFocus.krsm, ranges.length ? ranges : rangesOf(aDeckForFocus, null), n)
  }, [aDeckForFocus, focusA, n])
  const stops = useMemo(() => (range ? sliceStops(range[0], range[1], STEPS) : []), [range])
  const d = stops[Math.min(stop, stops.length - 1)] ?? 0
  const plane: Plane | null = cutOn && range ? { n, d } : null

  useEffect(() => {
    if (!playing) return
    const t = window.setInterval(() => setStop((s) => (s + 1) % STEPS), 450)
    return () => window.clearInterval(t)
  }, [playing])

  // 두 번째 덱을 옮겨 겹치기 — 고른 부품끼리(없으면 덱끼리)의 중심을 맞춘다
  const bDeckForFocus = b.detail?.data ?? b.base.data
  const offB: Vec3 = useMemo(() => {
    if (!align || !aDeckForFocus || !bDeckForFocus) return [0, 0, 0]
    const ca = centerOf(aDeckForFocus.krsm, rangesOf(aDeckForFocus, focusA != null && focusB != null ? focusA : null))
    const cb = centerOf(bDeckForFocus.krsm, rangesOf(bDeckForFocus, focusA != null && focusB != null ? focusB : null))
    return ca && cb ? [ca[0] - cb[0], ca[1] - cb[1], ca[2] - cb[2]] : [0, 0, 0]
  }, [align, aDeckForFocus, bDeckForFocus, focusA, focusB])

  const layers: ViewLayer[] = useMemo(() => {
    const out: ViewLayer[] = []
    const ad = a.detail?.data
    if (a.base.data) out.push({ key: 'a', krsm: a.base.data.krsm, parts: a.base.data.summary.parts, offset: [0, 0, 0], colorOf, hidden: hiddenA,
                                skip: ad ? new Set(ad.summary.parts.map((p) => p.pid)) : undefined })
    if (ad) out.push({ key: 'a:detail', krsm: ad.krsm, parts: ad.summary.parts, offset: [0, 0, 0], colorOf, hidden: hiddenA })
    if (showB && b.base.data) {
      const bd = b.detail?.data
      out.push({ key: 'b', krsm: b.base.data.krsm, parts: b.base.data.summary.parts, offset: offB, colorOf, hidden: NONE, faint: true,
                 skip: bd ? new Set(bd.summary.parts.map((p) => p.pid)) : undefined })
      if (bd) out.push({ key: 'b:detail', krsm: bd.krsm, parts: bd.summary.parts, offset: offB, colorOf, hidden: NONE, faint: true })
    }
    return out
  }, [a.base.data, a.detail?.data, b.base.data, b.detail?.data, hiddenA, showB, offB])

  const segsA = useMemo(() => (plane && a.base.data ? deckSections(a.base.data, a.detail?.data, hiddenA, plane) : null),
    [plane?.d, plane?.n, a.base.data, a.detail?.data, hiddenA]) // eslint-disable-line react-hooks/exhaustive-deps
  const segsB = useMemo(() => {
    if (!plane || !showB || !b.base.data) return null
    return deckSections(b.base.data, b.detail?.data, NONE, { n: plane.n, d: plane.d - dot(plane.n, offB) })   // 옮김 전 B 좌표의 평면
  }, [plane?.d, plane?.n, showB, b.base.data, b.detail?.data, offB]) // eslint-disable-line react-hooks/exhaustive-deps

  const sections3d: SectionLines[] = useMemo(() => [
    ...(segsA ? [{ key: 'a', offset: [0, 0, 0] as Vec3, dashed: false, segs: segsA, colorOf }] : []),
    ...(segsB ? [{ key: 'b', offset: offB, dashed: true, segs: segsB, colorOf }] : []),
  ], [segsA, segsB, offB])
  const basis = useMemo(() => planeBasis(n), [n])
  const plot: PlotLayer[] = useMemo(() => {
    const to2d = (m: Map<number, Float32Array>, off: Vec3) => new Map([...m].map(([pid, s]) => [pid, toPlane2D(s, basis, off)]))
    return [
      ...(segsA ? [{ key: 'a', label: fileA?.filename ?? '이 덱', segs: to2d(segsA, [0, 0, 0]), colorOf, dashed: false }] : []),
      ...(segsB ? [{ key: 'b', label: '두 번째 덱', segs: to2d(segsB, offB), colorOf, dashed: true }] : []),
    ]
  }, [segsA, segsB, basis, offB, fileA?.filename])
  const axisLabels: [string, string] = dir === 'x' ? ['Y', 'Z'] : dir === 'y' ? ['X', 'Z'] : dir === 'z' ? ['X', 'Y'] : ['u', 'v']

  // 부품 찾기 — 이 덱과(있으면) 두 번째 덱에서 함께
  const [q, setQ] = useState('')
  const [found, setFound] = useState<{ a: PartSearch; b: PartSearch | null } | null>(null)
  const search = useMutation({
    mutationFn: async (query: string) => ({
      a: await searchParts(A.session_id, A.file_id, query),
      b: B ? await searchParts(B.session_id, B.file_id, query).catch(() => null) : null,
    }),
    onSuccess: (r) => {
      setFound(r)
      if (r.a.items[0]) choose(r.a.items[0].pid, r.b?.items[0]?.pid ?? null)
    },
  })
  function choose(pidA: number | null, pidB: number | null = focusB) {
    if (pidA != null && a.tooBig) setPicksA((s) => (s.includes(pidA) ? s : [...s, pidA]))   // 큰 덱 — 고르면 받는다
    setFocusA(pidA)
    setFocusB(pidB)
    if (pidA != null) {
      setCutOn(true)
      setStop(Math.floor(STEPS / 2))
      setFit('focus')
    }
    setFrame((f) => f + 1)
  }

  useEffect(() => {
    const pid = asked.current
    if (pid == null || !(a.base.data || a.tooBig)) return
    asked.current = null
    if (a.tooBig) setPicksA((s) => (s.includes(pid) ? s : [...s, pid]))
    setFocusA(pid)
    setXray(true)                    // 속에 든 부품도 보이게
    setFrame((f) => f + 1)
  }, [a.base.data, a.tooBig])

  const exact = useMutation({
    mutationFn: () => sectionCompare({ a: A, b: B && showB ? B : null, axis: dir === 'view' ? 'auto' : dir, at: dir === 'view' ? null : d,
                                       mode: B && showB ? 'overlay' : 'panels' }),
  })
  // 그림은 image/svg+xml Blob 을 BlobImg 가 <img> 로 그린다 — 주소는 그려지면 바로 거둔다(사용자 결정 12-13 Q-a · 새 탭은 열리지 않는다).
  // 내려받기는 단추 — 누를 때만 octet-stream 주소를 지어 받고 바로 거둔다(사용자 결정 12-13 Q3 · 리포트 그림 내려받기와 같은 꼴). 링크로 걸어 두면
  // 「링크를 새 탭에서 열기」 길이 생겨 svg 형이면 그 SVG 가 콘솔 원천의 문서로 열리고(남의 덱에서 온 파트 제목이 든다 · 보안 검토 R8),
  // octet-stream 이어도 받는 이름이 blob 주소의 UUID 이며 살아 있는 주소가 남는다
  const svgImg = useMemo(() => (exact.data ? new Blob([exact.data.svg], { type: 'image/svg+xml' }) : null), [exact.data])
  const sec = exact.data
  const saveSection = (r: NonNullable<typeof sec>) => {
    const stem = (f: string) => f.replace(/\.[^.]+$/, '')
    const at = typeof r.summary.at === 'number' && Number.isFinite(r.summary.at) ? String(Number(r.summary.at.toPrecision(4))) : null
    downloadBlob(new Blob([r.svg], { type: 'application/octet-stream' }),
                 svgFileName(['단면', stem(r.a.filename), r.b && stem(r.b.filename), r.summary.axis, at]))
  }

  const sa = a.base.data?.summary
  // 큰 덱(413)은 표면 없이 파트 표(파일 메타)로 목록을 보인다 — 고른 부품만 받는다
  const metaParts = ((fileA?.meta?.modelmeta?.parts ?? []) as { pid: number; title: string }[])
  const partsA: { pid: number; title: string }[] = a.tooBig ? metaParts : (sa?.parts ?? [])
  const filterText = q.trim().toLowerCase()
  // 글자 그대로 맞는 부품이 없으면(「디스플레이」 처럼 뜻으로 찾은 말) 목록은 거르지 않는다 — 찾기 결과가 따로 있다
  const localHits = filterText ? partsA.filter((p) => p.title.toLowerCase().includes(filterText) || String(p.pid) === filterText) : partsA
  const listed = filterText && !localHits.length ? partsA : localHits
  const titleOf = (deck: Deck | undefined, pid: number | null) => deck?.summary.parts.find((p) => p.pid === pid)?.title ?? ''
  const focusList = [...(focusA != null ? [{ key: 'a', pid: focusA }] : []), ...(focusB != null && segsB ? [{ key: 'b', pid: focusB }] : [])]

  return (
    <div className="space-y-3">
      <Link to={`/sessions/${id}`} className="text-xs text-muted flex items-center gap-1"><ArrowLeft size={12} /> {session.data?.name ?? '세션'}</Link>
      <div className="flex items-center gap-2 flex-wrap">
        <h1 className="text-lg font-semibold">{fileA?.filename ?? `파일 ${fid}`} — 3D</h1>
        {sa && <Badge tone="running">{sa.mode_used === 'parts' ? '파트별 경계면' : '겉면'}</Badge>}
        {sa && <span className="text-xs text-muted">파트 {partsA.length.toLocaleString()} · 삼각형 {sa.n_triangles.toLocaleString()} · {fmtBytes(sa.bin_bytes)}</span>}
      </div>
      {sa?.fallback && <div className="text-xs text-warning">{sa.fallback}</div>}
      {/* 그리지 않은 것을 말한다 — 리더가 읽지 않는 요소 카드 · 믿을 수 없는 2차 파트 · 빠진 절점 등(바이너리 알림 그대로) */}
      {sa && (sa.notes.length > 0 || Object.keys(sa.skipped.unread_elements ?? {}).length > 0 || sa.skipped.second_order_pids.length > 0) && (
        <details className="text-xs text-warning">
          <summary className="cursor-pointer">
            표면 알림 {sa.notes.length}
            {Object.keys(sa.skipped.unread_elements ?? {}).length > 0 && ` · 그리지 않은 요소 카드 ${Object.entries(sa.skipped.unread_elements ?? {}).map(([k, n]) => `${k} ${n}`).join(', ')}`}
            {sa.skipped.second_order_pids.length > 0 && ` · 뺀 2차 파트 ${sa.skipped.second_order_pids.length}`}
          </summary>
          <ul className="list-disc pl-5 text-muted">{sa.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
        </details>
      )}
      {a.tooBig && (
        <div className="text-xs text-warning">
          {errorMessage(a.whole.error)} — 부품을 찾거나 목록의 눈 단추로 고른 부품만 받아 봅니다({picksA.length}개 받음).
        </div>
      )}
      {(a.whole.isLoading || a.base.isLoading) && <div className="text-sm text-muted flex items-center gap-2"><Spinner /> 표면을 만드는 중… 큰 덱은 처음 한 번 수십 초 걸립니다</div>}
      {a.whole.isError && !a.tooBig && <div className="text-sm text-danger whitespace-pre-line">{errorMessage(a.whole.error)}</div>}
      {a.base.isError && a.tooBig && <div className="text-sm text-danger whitespace-pre-line">{errorMessage(a.base.error)}</div>}

      {(a.base.data || a.tooBig) && (
        <div className="grid gap-3 lg:grid-cols-[300px_1fr]">
          <Card className="self-start">
            <CardHeader className="text-sm font-medium flex items-center gap-2"><Search size={14} /> 부품 찾기</CardHeader>
            <CardBody className="space-y-2 text-xs">
              <form className="flex gap-1" onSubmit={(e) => { e.preventDefault(); if (q.trim()) search.mutate(q.trim()) }}>
                <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="카메라 브라켓 · BATT · PID" aria-label="부품 찾기" className="text-xs" />
                <Button size="sm" variant="primary" type="submit" className="shrink-0 whitespace-nowrap" disabled={!q.trim() || search.isPending}>
                  {search.isPending ? <Spinner /> : '찾기'}
                </Button>
              </form>
              <div className="text-muted">글자를 치면 목록을 거르고, 찾기는 뜻으로 찾습니다(사전 · 약어 · 필요하면 LLM).</div>
              {search.isError && <div className="text-danger whitespace-pre-line">{errorMessage(search.error)}</div>}
              {found && (
                <div className="space-y-1 border-t border-border pt-2">
                  {!found.a.items.length && <div className="text-muted">「{found.a.query}」 에 맞는 부품이 없습니다</div>}
                  {found.a.items.slice(0, 8).map((it) => (
                    <button key={it.pid} type="button" onClick={() => choose(it.pid, found.b?.items[0]?.pid ?? null)}
                            className={`w-full text-left rounded px-1.5 py-1 hover:bg-muted/10 ${focusA === it.pid ? 'bg-primary/10' : ''}`}>
                      <div className="flex items-center gap-1.5">
                        <span className="inline-block w-2.5 h-2.5 rounded-sm shrink-0" style={{ background: colorOf(it.pid) }} />
                        <b className="truncate">{it.title || `PID ${it.pid}`}</b>
                        <span className="ml-auto text-muted">{Math.round(it.score * 100)}</span>
                      </div>
                      <div className="text-[10px] text-muted truncate">PID {it.pid} · {it.why.join(' · ')}</div>
                    </button>
                  ))}
                  {found.a.llm.state === 'ok' && found.a.llm.why && <div className="text-[10px] text-muted">LLM — {found.a.llm.why}</div>}
                  {found.a.llm.state === 'error' && <div className="text-[10px] text-warning">LLM 보조 안 됨 — {found.a.llm.note}(사전 결과만)</div>}
                  {found.b && (
                    <div className="text-[10px] text-muted">두 번째 덱 — {found.b.items[0] ? `${found.b.items[0].title} (PID ${found.b.items[0].pid})` : '맞는 부품 없음'}</div>
                  )}
                </div>
              )}
              <div className="border-t border-border pt-2 space-y-0.5 max-h-[420px] overflow-y-auto">
                <div className="flex items-center gap-2 text-muted pb-1">
                  <span>부품 {listed.length.toLocaleString()}{filterText && localHits.length ? ` / ${partsA.length.toLocaleString()}` : ''}</span>
                  {!a.tooBig && <button type="button" className="ml-auto underline" onClick={() => setHiddenA(new Set())}>모두 보이기</button>}
                  {!a.tooBig && <button type="button" className="underline" onClick={() => setHiddenA(new Set(listed.map((p) => p.pid)))}>모두 숨기기</button>}
                  {a.tooBig && picksA.length > 0 && <button type="button" className="ml-auto underline" onClick={() => { setPicksA([]); setFocusA(null) }}>받은 것 모두 빼기</button>}
                </div>
                {listed.slice(0, 400).map((p) => (
                  <div key={p.pid} className={`flex items-center gap-1.5 rounded px-1 ${focusA === p.pid ? 'bg-primary/10' : ''}`}>
                    {a.tooBig ? (
                      <button type="button" title={picksA.includes(p.pid) ? '빼기' : '받아 보기'} aria-label={`${p.title || `PID ${p.pid}`} ${picksA.includes(p.pid) ? '빼기' : '받아 보기'}`} className="text-muted"
                              onClick={() => setPicksA((s) => (s.includes(p.pid) ? s.filter((x) => x !== p.pid) : [...s, p.pid]))}>
                        {picksA.includes(p.pid) ? <Eye size={12} /> : <EyeOff size={12} />}
                      </button>
                    ) : (
                      <button type="button" title={hiddenA.has(p.pid) ? '보이기' : '숨기기'} aria-label={`${p.title || `PID ${p.pid}`} ${hiddenA.has(p.pid) ? '보이기' : '숨기기'}`} className="text-muted"
                              onClick={() => setHiddenA((h) => { const x = new Set(h); if (x.has(p.pid)) x.delete(p.pid); else x.add(p.pid); return x })}>
                        {hiddenA.has(p.pid) ? <EyeOff size={12} /> : <Eye size={12} />}
                      </button>
                    )}
                    <span className="inline-block w-2.5 h-2.5 rounded-sm shrink-0" style={{ background: colorOf(p.pid) }} />
                    <button type="button" className="truncate text-left flex-1" onClick={() => choose(p.pid)}>{p.title || `PID ${p.pid}`}</button>
                    <span className="text-[10px] text-muted">{p.pid}</span>
                  </div>
                ))}
                {listed.length > 400 && <div className="text-muted">… 외 {(listed.length - 400).toLocaleString()} — 글자로 거르라</div>}
              </div>
            </CardBody>
          </Card>

          <div className="space-y-3 min-w-0">
            <Card>
              <CardBody className="space-y-2">
                <div className="flex items-center gap-3 flex-wrap text-xs">
                  <label className="flex items-center gap-1"><input type="checkbox" checked={xray} onChange={(e) => setXray(e.target.checked)} /> 속 보기(고른 부품만 남기고 비침)</label>
                  <label className="flex items-center gap-1"><input type="checkbox" checked={cutOn} onChange={(e) => setCutOn(e.target.checked)} /> 평면으로 자르기</label>
                  <Button size="sm" variant="ghost" onClick={() => setFrame((f) => f + 1)}><Crosshair size={13} /> {focusA != null ? '부품에 맞추기' : '전체 맞추기'}</Button>
                  {focusA != null && <Button size="sm" variant="ghost" onClick={() => choose(null, null)}>고른 부품 풀기</Button>}
                  {(a.detail?.isLoading || b.detail?.isLoading) && <span className="text-muted flex items-center gap-1"><Spinner /> 고른 부품을 자세히 받는 중</span>}
                </div>
                {a.tooBig && !picksA.length && (
                  <div className="text-xs text-muted">이 덱은 커서 전체를 보내지 않습니다 — 왼쪽에서 부품을 찾거나 고르면 그 부품이 여기 보입니다.</div>
                )}
                <PanelBoundary name="3D 뷰어">
                  <MeshViewer3D layers={layers} focus={focusA != null ? { key: a.detail?.data ? 'a:detail' : 'a', pid: focusA } : null}
                                xray={xray} clip={plane} sections={sections3d} frame={frame} viewDir={viewDir}
                                onPick={(key, pid, elem) => setPicked(pid != null ? { key, pid, elem } : null)} />
                </PanelBoundary>
                <div className="text-xs">
                  {picked ? (
                    <span>
                      {picked.key.startsWith('b') ? '두 번째 덱' : '이 덱'} · <b>{titleOf(picked.key.startsWith('b') ? (b.detail?.data ?? b.base.data) : (a.detail?.data ?? a.base.data), picked.pid) || `PID ${picked.pid}`}</b>
                      {' '}(PID {picked.pid}{picked.elem != null ? ` · 요소 ${picked.elem}` : ''})
                      {!picked.key.startsWith('b') && <Button size="sm" variant="ghost" onClick={() => choose(picked.pid)}><Scissors size={12} /> 이 부품 단면</Button>}
                    </span>
                  ) : <span className="text-muted">끌어서 돌리기 · 휠로 확대 · 부품을 누르면 이름이 나옵니다</span>}
                </div>
              </CardBody>
            </Card>

            <Card>
              <CardHeader className="text-sm font-medium flex items-center gap-2"><Scissors size={14} /> 단면 넘겨 보기
                {focusA != null && <span className="text-xs text-muted font-normal">— {titleOf(aDeckForFocus, focusA) || `PID ${focusA}`} 가 걸친 범위</span>}
              </CardHeader>
              <CardBody className="space-y-2 text-xs">
                <div className="flex items-center gap-1 flex-wrap">
                  <span className="text-muted mr-1">방향</span>
                  {(['x', 'y', 'z'] as const).map((k) => (
                    <Button key={k} size="sm" variant={dir === k ? 'primary' : 'ghost'} onClick={() => { setDir(k); setCutOn(true) }}>{k.toUpperCase()}</Button>
                  ))}
                  <Button size="sm" variant={dir === 'view' ? 'primary' : 'ghost'} title="지금 3D 에서 보고 있는 방향으로 자릅니다"
                          onClick={() => { setViewN(norm3(viewDir.current)); setDir('view'); setCutOn(true) }}>보는 방향</Button>
                  <span className="mx-2 text-muted">|</span>
                  <Button size="sm" variant="ghost" disabled={!cutOn} onClick={() => setStop((s) => Math.max(0, s - 1))} aria-label="앞 단면"><ChevronLeft size={14} aria-hidden /></Button>
                  <Button size="sm" variant="ghost" disabled={!cutOn} onClick={() => setPlaying((p) => !p)} aria-label={playing ? '단면 넘기기 멈춤' : '단면 자동 넘기기'}>{playing ? <Pause size={13} aria-hidden /> : <Play size={13} aria-hidden />}</Button>
                  <Button size="sm" variant="ghost" disabled={!cutOn} onClick={() => setStop((s) => Math.min(STEPS - 1, s + 1))} aria-label="다음 단면"><ChevronRight size={14} aria-hidden /></Button>
                  <span className="ml-auto text-muted">{stop + 1} / {STEPS}</span>
                </div>
                <input type="range" min={0} max={STEPS - 1} value={stop} disabled={!cutOn} className="w-full"
                       onChange={(e) => { setCutOn(true); setStop(Number(e.target.value)) }} />
                {range && (
                  <div className="text-muted">
                    {dir === 'view' ? '보는 방향' : dir.toUpperCase()} = <b className="text-fg">{d.toPrecision(5)}</b> · 범위 {range[0].toPrecision(5)} ~ {range[1].toPrecision(5)}
                    <span className="ml-3">
                      2D 칸 <button type="button" className={fit === 'focus' ? 'underline text-fg' : 'underline'} onClick={() => setFit('focus')}>부품에 맞춤</button>
                      {' · '}<button type="button" className={fit === 'all' ? 'underline text-fg' : 'underline'} onClick={() => setFit('all')}>전체</button>
                    </span>
                  </div>
                )}
                {cutOn ? <SectionPlot layers={plot} focus={focusList} fit={fit} axisLabels={axisLabels} /> : (
                  <div className="text-muted">부품을 찾거나 방향을 고르면 그 자리부터 단면이 나옵니다.</div>
                )}
                <div className="text-[10px] text-muted">훑어보기 단면입니다(표면 삼각형 ∩ 평면). 정확한 비교는 아래 「정확한 단면 그림」(엔진 section — 요소 모서리 ∩ 평면).</div>
              </CardBody>
            </Card>

            <Card>
              <CardHeader className="text-sm font-medium">다른 과제 덱과 비교</CardHeader>
              <CardBody className="space-y-2 text-xs">
                <DeckPicker value={B} exclude={A} onChange={(r) => { setB(r); setFocusB(null) }} />
                {B && (
                  <div className="flex items-center gap-3 flex-wrap">
                    <label className="flex items-center gap-1"><input type="checkbox" checked={showB} onChange={(e) => setShowB(e.target.checked)} /> 보이기</label>
                    <label className="flex items-center gap-1"><input type="checkbox" checked={align} onChange={(e) => setAlign(e.target.checked)} /> 중심 맞추기(고른 부품끼리 · 없으면 덱끼리)</label>
                    {b.base.isLoading && <span className="flex items-center gap-1 text-muted"><Spinner /> 두 번째 덱 표면을 만드는 중</span>}
                    {b.base.isError && <span className="text-danger whitespace-pre-line">{errorMessage(b.base.error)}</span>}
                    {b.base.data?.summary.fallback && <span className="text-warning">{b.base.data.summary.fallback}</span>}
                    {focusB != null && <span>두 번째 덱의 부품 <b>{titleOf(bDeckForFocus, focusB) || `PID ${focusB}`}</b></span>}
                  </div>
                )}
                <div className="flex items-center gap-2 flex-wrap pt-1 border-t border-border">
                  <Button size="sm" variant="outline" disabled={exact.isPending || dir === 'view' || !cutOn} onClick={() => exact.mutate()}
                          title={dir === 'view' ? '정확한 단면 그림은 X · Y · Z 방향만 됩니다' : undefined}>
                    {exact.isPending ? <Spinner /> : <Scissors size={13} />} 정확한 단면 그림{B && showB ? '(두 덱 겹침)' : ''}
                  </Button>
                  <span className="text-muted">지금 방향 · 위치로 엔진이 그립니다 — 두 덱은 원래 좌표 그대로(중심 맞추기는 반영 안 됨)</span>
                </div>
                {exact.isError && <div className="text-danger whitespace-pre-line">{errorMessage(exact.error)}</div>}
                {svgImg && sec && (
                  <div className="space-y-1">
                    <BlobImg blob={svgImg} alt="단면 그림" className="w-full border border-border rounded bg-white" />
                    <button type="button" onClick={() => saveSection(sec)} className="inline-flex items-center gap-1 underline">
                      <Download size={12} /> SVG 내려받기
                    </button>
                  </div>
                )}
              </CardBody>
            </Card>
          </div>
        </div>
      )}
    </div>
  )
}

/** 두 번째 덱 고르기 — 보이는 세션(내 것 · 같은 그룹 · 전사)을 서버에서 찾아 과제별로 묶고, 그 세션의 덱을 고른다. */
function DeckPicker({ value, exclude, onChange }: { value: DeckRef | null; exclude: DeckRef; onChange: (r: DeckRef | null) => void }) {
  const [sid, setSid] = useState(value?.session_id ?? '')
  const files = useQuery({ queryKey: ['session-files', sid], queryFn: () => listFiles(sid), enabled: !!sid })
  const decks = (files.data ?? []).filter((f) => isDeck(f) && !(sid === exclude.session_id && f.id === exclude.file_id))
  return (
    <div className="flex items-center gap-2 flex-wrap">
      <span className="text-muted">두 번째 덱</span>
      <SessionPicker scope="all" groupByTask value={sid} placeholder="과제 · 세션…" onChange={(id) => { setSid(id); onChange(null) }} />
      {sid && (
        <div className="w-56">
          <Select value={value?.file_id ?? ''} onChange={(e) => onChange(e.target.value ? { session_id: sid, file_id: Number(e.target.value) } : null)}
                  className="h-8 text-xs" aria-label="두 번째 덱 고르기">
            <option value="">덱…</option>
            {decks.map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
          </Select>
        </div>
      )}
      {files.isError && <QueryError error={files.error} onRetry={() => files.refetch()} what="이 세션의 파일을 불러오지 못했습니다" />}
      {sid && files.data && !decks.length && <span className="text-muted">이 세션에는 덱이 없습니다</span>}
      {value && <Button size="sm" variant="ghost" onClick={() => { onChange(null); setSid('') }}>빼기</Button>}
    </div>
  )
}
