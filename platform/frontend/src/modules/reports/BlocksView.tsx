// 원본 블록 보기 — 리포트 원본에 임베드된 블록 전부(GET /reports/{id}/blocks)와 블록 하나를 경로로 파고들기(/blocks/{name}?path=&limit=&max_bytes=). 잘리면 잘렸다고 말한다
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, ChevronRight, CornerLeftUp } from 'lucide-react'
import { reportBlocks } from '@/shared/api/endpoints'
import type { ReportBlocks } from '@/shared/api/types'
import { Badge, Button, EmptyState, Input, Select, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'
import { cn, fmtBytes } from '@/shared/lib/cn'
import { reportBlock, type ReportBlockValue } from './api'

const LIMITS = [20, 50, 200, 1000]
const MAX_BYTES: [number, string][] = [[60_000, '60 KB'], [200_000, '200 KB'], [1_000_000, '1 MB'], [4_000_000, '4 MB']]
const RAW_SHOW = 200_000   // 원문 글자 상한(화면) — 넘으면 잘라 보이고 그렇게 말한다

/** 값 한 줄 미리보기 — 꼴과 크기 */
function preview(v: unknown): string {
  if (v === null) return 'null'
  if (Array.isArray(v)) return `배열 ${v.length}개`
  if (typeof v === 'object') {
    const keys = Object.keys(v as object)
    return `객체 · 키 ${keys.length}개${keys.length ? ` (${keys.slice(0, 4).join(', ')}${keys.length > 4 ? ' …' : ''})` : ''}`
  }
  const s = typeof v === 'string' ? JSON.stringify(v) : String(v)
  return s.length > 100 ? `${s.slice(0, 100)}…` : s
}
const isBranch = (v: unknown) => v !== null && typeof v === 'object'

export function BlocksView({ reportId, kind }: { reportId: string; kind: string }) {
  const q = useQuery<ReportBlocks>({ queryKey: ['report-blocks', reportId], queryFn: () => reportBlocks(reportId) })
  const [pick, setPick] = useState<string | null>(null)
  if (q.isLoading) return <Spinner />
  if (q.isError) return <QueryError error={q.error} onRetry={() => q.refetch()} what="블록 목록을 불러오지 못했습니다" />
  const blocks = q.data?.blocks ?? []
  if (!blocks.length) return <EmptyState title="임베드 블록 없음" hint="원본 리포트에 데이터 블록이 없습니다." />
  return (
    <div className="grid gap-3 lg:grid-cols-[17rem_minmax(0,1fr)] text-[11px]">
      <div className="space-y-1">
        <div className="text-muted">
          블록 {q.data!.n_blocks}개 · 정규화가 아직 해석하지 않는 것 {q.data!.n_unread}개
          <div className="text-[10px]">「해석 안 함」 은 못 쓴다는 뜻이 아니라 전용 화면이 읽지 않는다는 뜻 — 여기서 원본을 끝까지 봅니다.</div>
        </div>
        <ul className="border border-border rounded divide-y divide-border max-h-[32rem] overflow-auto" aria-label="임베드 블록">
          {blocks.map((b) => (
            <li key={b.name}>
              <button onClick={() => setPick(b.name)} aria-current={pick === b.name}
                      className={cn('w-full text-left px-2 py-1.5 hover:bg-bg', pick === b.name && 'bg-primary/10')}>
                <div className="flex items-center gap-1">
                  <span className="mono font-medium truncate flex-1" title={b.name}>{b.name}</span>
                  {!b.read_by_parser && <Badge title="정규화가 아직 해석하지 않는 블록">해석 안 함</Badge>}
                </div>
                <div className="text-[10px] text-muted">{b.type}{b.count != null ? ` · ${b.count}` : ''} · {fmtBytes(b.bytes)}</div>
              </button>
            </li>
          ))}
        </ul>
      </div>
      <div className="min-w-0">
        {pick
          ? <BlockInspector key={pick} reportId={reportId} name={pick} kind={kind} />
          : <div className="text-muted py-6 text-center">왼쪽에서 블록을 고르면 값을 경로로 파고듭니다.</div>}
      </div>
    </div>
  )
}

function BlockInspector({ reportId, name, kind }: { reportId: string; name: string; kind: string }) {
  const [path, setPath] = useState<string[]>([])
  const [limit, setLimit] = useState(50)
  const [maxBytes, setMaxBytes] = useState(200_000)
  const [typed, setTyped] = useState('')
  // sphere 의 results 통째는 원본 전체(각도 시계열까지)를 읽는다 — 누를 때만 읽는다
  const heavy = kind === 'sphere' && name === 'results' && path.length === 0
  const [heavyOk, setHeavyOk] = useState(false)
  const pathStr = path.join('.')
  const q = useQuery<ReportBlockValue>({
    queryKey: ['report-block', reportId, name, pathStr, limit, maxBytes],
    queryFn: () => reportBlock(reportId, name, { path: pathStr, limit, max_bytes: maxBytes }),
    enabled: !heavy || heavyOk,
  })
  const go = (segs: string[]) => { setPath(segs); setTyped(segs.join('.')) }
  const v = q.data

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-1" aria-label="경로">
        <button className="mono font-medium hover:text-primary" onClick={() => go([])}>{name}</button>
        {path.map((seg, i) => (
          <span key={i} className="inline-flex items-center gap-1">
            <ChevronRight size={11} className="text-muted" aria-hidden />
            <button className="mono hover:text-primary" onClick={() => go(path.slice(0, i + 1))}>{seg}</button>
          </span>
        ))}
        {path.length > 0 && (
          <Button size="sm" variant="ghost" className="h-6 px-1.5" onClick={() => go(path.slice(0, -1))} aria-label="한 단계 위로">
            <CornerLeftUp size={12} aria-hidden />
          </Button>
        )}
      </div>
      <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); go(typed.split('.').map((x) => x.trim()).filter(Boolean)) }}>
        <div className="w-60"><Input className="h-7 text-xs mono" value={typed} onChange={(e) => setTyped(e.target.value)}
                                     placeholder="하위 경로 a.b.0.c" aria-label="하위 경로" /></div>
        <Button size="sm" type="submit">경로로 가기</Button>
        <div className="w-28">
          <Select className="h-7 text-xs" aria-label="배열을 앞에서 몇 개" value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
            {LIMITS.map((n) => <option key={n} value={n}>앞 {n}개</option>)}
          </Select>
        </div>
        <div className="w-28">
          <Select className="h-7 text-xs" aria-label="응답 크기 상한" value={maxBytes} onChange={(e) => setMaxBytes(Number(e.target.value))}>
            {MAX_BYTES.map(([n, l]) => <option key={n} value={n}>상한 {l}</option>)}
          </Select>
        </div>
        {q.isFetching && <Spinner className="text-muted" />}
      </form>

      {heavy && !heavyOk ? (
        <div className="rounded border border-warning/40 bg-warning/10 p-2 space-y-1.5">
          <div className="text-warning flex items-center gap-1"><AlertTriangle size={12} aria-hidden /> results 통째는 원본 전체(각도마다 시계열까지)를 읽어 무겁습니다.</div>
          <div className="text-muted">각도 하나만 보려면 위 경로 칸에 순번(예 <span className="mono">0</span>)을 넣고 「경로로 가기」.</div>
          <Button size="sm" variant="outline" onClick={() => setHeavyOk(true)}>그래도 통째로 읽기</Button>
        </div>
      ) : q.isLoading ? <Spinner /> : q.isError ? (
        <QueryError error={q.error} onRetry={() => q.refetch()} what="블록을 불러오지 못했습니다" />
      ) : v && !v.found ? (
        <div className="rounded border border-border p-2 space-y-1">
          <div className="text-danger">{v.note ?? '찾지 못했습니다'}</div>
          {v.walked != null && <div className="text-muted">여기까지는 있습니다 — <span className="mono">{v.walked || name}</span></div>}
          {!!v.available?.length && <div className="text-muted">블록 이름: <span className="mono">{v.available.join(', ')}</span></div>}
        </div>
      ) : v ? (
        <ValueView v={v} onDrill={(k) => go([...path, k])} />
      ) : null}
    </div>
  )
}

function ValueView({ v, onDrill }: { v: ReportBlockValue; onDrill: (key: string) => void }) {
  const val = v.value
  const t = v.truncated
  const raw = val === undefined ? '' : JSON.stringify(val, null, 1) ?? ''
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-muted">
        {v.shape && <span>{v.shape.type}{v.shape.count != null ? ` · ${v.shape.count}` : ''}</span>}
        {v.bytes != null && <span>· 약 {fmtBytes(v.bytes)}</span>}
        {v.read_by_parser === false && <Badge>해석 안 함</Badge>}
      </div>
      {t && (
        <div role="status" className="rounded border border-warning/40 bg-warning/10 px-2 py-1 text-warning">
          {t.kind === 'too_big'
            ? `통째로는 너무 큽니다(약 ${fmtBytes(t.bytes ?? 0)} · 상한 ${fmtBytes(t.max_bytes ?? 0)}) — 하위 경로로 좁히거나 상한을 올리십시오.`
            : `잘라서 보입니다 — 전체 ${t.total} 가운데 앞 ${t.returned}개(${t.kind === 'limit' ? '「앞 n개」 거름' : '크기 상한'}).`}
        </div>
      )}
      {v.note && !t && <div className="text-muted">{v.note}</div>}
      {val === null && v.shape && v.shape.type !== 'null' && t?.kind === 'too_big' ? (
        !!v.shape.sub_keys?.length && (
          <div className="space-y-1">
            <div className="text-muted">하위 키(앞 {v.shape.sub_keys.length}개) — 눌러 파고드십시오</div>
            <div className="flex flex-wrap gap-1">
              {v.shape.sub_keys.map((k) => <button key={k} onClick={() => onDrill(k)} className="mono rounded border border-border px-1.5 py-0.5 hover:border-primary">{k}</button>)}
            </div>
          </div>
        )
      ) : isBranch(val) ? (
        <div className="border border-border rounded max-h-[26rem] overflow-auto">
          <table className="w-full">
            <tbody>
              {(Array.isArray(val) ? val.map((x, i) => [String(i), x] as const) : Object.entries(val as Record<string, unknown>)).map(([k, x]) => (
                <tr key={k} className="border-t border-border/60 first:border-t-0">
                  <td className="px-2 py-1 mono text-muted align-top whitespace-nowrap">{k}</td>
                  <td className="px-2 py-1 mono break-all">{preview(x)}</td>
                  <td className="px-1 py-1 w-8 text-right">
                    {isBranch(x) && (
                      <button onClick={() => onDrill(k)} className="text-muted hover:text-primary" aria-label={`${k} 로 파고들기`}>
                        <ChevronRight size={13} aria-hidden />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <pre className="mono text-[11px] bg-bg rounded p-2 whitespace-pre-wrap break-all">{raw}</pre>
      )}
      {isBranch(val) && (
        <details>
          <summary className="cursor-pointer text-muted">JSON 원문{raw.length > RAW_SHOW ? ` — 앞 ${RAW_SHOW.toLocaleString()}자만` : ''}</summary>
          <pre className="mono text-[10px] bg-bg rounded p-2 mt-1 max-h-[26rem] overflow-auto whitespace-pre-wrap break-all">{raw.slice(0, RAW_SHOW)}</pre>
        </details>
      )}
    </div>
  )
}
