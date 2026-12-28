// 세션의 「개정 따라가기」 — 계보 · 적용 요약 · 거절 줄 · 파생 목록과, 이월 묶음을 끌어 놓아 파생 세션을 짓는 자리(DF-RL1 · DF-RL7)
import { useRef, useState } from 'react'
import axios from 'axios'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { GitFork, Upload } from 'lucide-react'
import { deriveSession, getSession, sessionJsonFile, sessionLineage, type DeriveOpts } from '@/shared/api/endpoints'
import { errorMessage } from '@/shared/api/client'
import type { DerivedFrom, FoldedWords, SessionFile, SessionLineage, SessionSummary } from '@/shared/api/types'
import { Badge, Button, Card, CardBody, CardHeader, Input, Select, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'
import { fmtDate } from '@/shared/lib/cn'
import { AttachmentReview } from './AttachmentReview'

const STATE_LABEL: Record<string, string> = { final: '확정', draft: '초안 — 사람 판정이 남았습니다' }
// 파생의 지금 걸음(적용 잡, 인클루드 덱이면 적용 뒤 펼침 잡) — 펼침 실패를 「적용 실패」 로 말하지 않게 걸음 이름을 빼고 「파생」 으로
const JOB_LABEL: Record<string, string> = { queued: '파생 대기', running: '파생 중', done: '파생 끝', failed: '파생 실패' }
const JOB_TONE: Record<string, string> = { queued: 'default', running: 'running', done: 'succeeded', failed: 'failed' }

// 계획 · 보고에 적힌 낱말을 화면의 말로 — 모르는 낱말은 그대로 보인다(새 판의 바이너리가 더한 것을 숨기지 않는다)
const ACTION: Record<string, string> = { keep: '그대로', morph: '따라 변형', transform: '옮김', remesh: '새 메시', delete: '지움', add: '새 부품' }
const RESULT: Record<string, string> = { applied: '적용', skipped: '손대지 않음', refused: '거절' }
const POLICY: Record<string, string> = { refuse: '거절', geometric: '자리로 잇기', follow: '따라 옮기기', report: '알리기만', inherit: '물려받기' }
const said = (names: Record<string, string>, rows?: Record<string, number>) => Object.entries(rows ?? {}).map(([k, v]) => `${names[k] ?? k} ${v}`).join(' · ')

/** 서버 거절의 목록 칸(묶음 대조 · 크기 · 인클루드) — 메시지 뒤에 줄로 붙인다. */
function deriveError(e: unknown): string {
  const base = errorMessage(e)
  if (!axios.isAxiosError(e)) return base
  const d = (e.response?.data as { data?: { files?: { name: string; why?: string; bytes?: number; limit?: number }[]; includes?: { relpath: string; why: string }[] } } | undefined)?.data
  const lines = [
    ...(d?.files ?? []).map((f) => `· ${f.name} — ${f.why ?? `${f.bytes} 바이트(상한 ${f.limit})`}`),
    ...(d?.includes ?? []).map((i) => `· ${i.relpath} — ${i.why}`),
  ]
  return [base, ...lines].join('\n')
}

function Folded({ title, words }: { title: string; words?: FoldedWords }) {
  const rows = Object.entries(words ?? {})
  if (!rows.length) return null
  return (
    <div>
      <div className="text-muted mb-1">{title}</div>
      <table className="w-full text-[11px]">
        <thead><tr className="text-muted text-left"><th className="font-normal">낱말</th><th className="font-normal">수</th><th className="font-normal">앞 PID</th></tr></thead>
        <tbody>
          {rows.map(([k, v]) => (
            <tr key={k} className="border-t border-border/50"><td className="font-mono">{k}</td><td>{v.count}</td><td className="font-mono">{v.pids.join(', ') || '—'}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Summary({ data }: { data: SessionLineage }) {
  const s = data.summary
  if (!s) return null
  const counts = said(ACTION, s.counts)
  const results = said(RESULT, s.results)
  return (
    <div className="space-y-2">
      <div className="text-muted">계획 줄 — {counts || '없음'}{results && <> · 결과 — {results}</>}</div>
      {!!s.left_out && <div className="text-warning">덱에 넣지 않은 새 파트 {s.left_out}개 — 파트마다의 까닭은 적용 보고의 새 파트 줄에 있습니다.</div>}
      {s.ok !== undefined && (
        <div className="flex flex-wrap gap-x-3">
          <span>보고 {s.ok ? '통과' : '거절'} · 덱 {s.output_written ? '씀' : '안 씀'}</span>
          {s.quality && <span>새로 뒤집힌 요소 {s.quality.inverted} · 뒤집힌 셸 법선 {s.quality.flipped}</span>}
          {s.contacts && <span>새 파트 — 물려받은 접촉 {s.contacts.inherited} · 사람이 볼 것 {s.contacts.review}</span>}
        </div>
      )}
      <Folded title="거절(낱말별)" words={s.refusals} />
      <Folded title="경고(낱말별)" words={s.warnings} />
      {s.truncated && <div className="text-warning">요약이 1,500 자를 넘어 적은 낱말을 덜었습니다 — 거절 줄 전체는 아래 「거절 줄 보기」 에 있습니다.</div>}
    </div>
  )
}

/** 세션을 이름으로 잇는다 — 읽지 못했으면(지워졌거나 볼 수 없으면) 번호로. 번호는 말풍선에 남긴다 */
function SessionLink({ id }: { id: string }) {
  const q = useQuery({ queryKey: ['session', id], queryFn: () => getSession(id), retry: false, staleTime: 60_000 })
  return <Link to={`/sessions/${id}`} title={id} className={`text-primary hover:underline ${q.data ? 'font-medium' : 'font-mono'}`}>{q.data?.name ?? id}</Link>
}

const ACTOR_LABEL: Record<string, string> = { person: '사람이 보냄', ai: 'AI가 보냄', script: '스크립트가 보냄' }

/** 다른 서버로 가는 주소면 그 서버 이름 — 앱이 적은 주소라 누르기 전에 어디로 가는지 보인다. */
const hostOf = (url: string): string | null => {
  try { const u = new URL(url, window.location.href); return u.host === window.location.host ? null : u.host } catch { return null }
}

/** 부품 앱이 돌려준 덱의 출처 — 앱 · 항목 · 판, 앱의 화면 주소, 앱이 적은 바뀐 점. */
function AppOrigin({ d, sessionId }: { d: DerivedFrom; sessionId: string }) {
  return (
    <div className="space-y-1">
      <div>
        <Badge tone="running">{d.app}</Badge> {[d.item, d.revision].filter(Boolean).join(' · ')}
        {d.url && <> · <a href={d.url} target="_blank" rel="noreferrer" className="text-primary hover:underline">앱에서 보기</a>{hostOf(d.url) && <span className="text-muted"> ({hostOf(d.url)})</span>}</>}
      </div>
      <div className="text-muted">{[d.actor && ACTOR_LABEL[d.actor], d.app_version && `앱 ${d.app_version}`, d.at && fmtDate(d.at)].filter(Boolean).join(' · ')}</div>
      {!!d.notes?.length && <ul className="list-disc pl-4" aria-label="앱이 적은 바뀐 점">{d.notes.map((n, i) => <li key={i} className="break-words">{n}</li>)}</ul>}
      <Link to={`/sessions/${sessionId}?tab=compare`} className="font-medium text-primary hover:underline">원본과 무엇이 다른지 보기 →</Link>
    </div>
  )
}

// 다시 이은 엔티티 표 — 적용 보고의 policy · rebind[] · shared[](RB 보고 칸 — 이름 확정 12-19). 보고 JSON 을 그대로 읽는다
type RebindRow = { keyword: string; line: number; file: string | null; pid: number; kind: string; id: number | null; before: number; after: number;
                   max_mm: number; tol_mm: number; refused: number[] }
type SharedRow = { pid: number; nodes: number; with: string[]; neighbours: number; inverted: number; unchecked: number; min_ratio: number | null }
// 새 파트 줄(added[] — 접촉 물려받기 DF-RL3 (e)). contacts 는 조각이 있는 새 파트에만 있고 옛 바이너리 보고에는 없다
type ContactCarry = { from: number | null; to: number | null; type: string; other: number | null; other_type: string | null; how: string; set: number | null; new_set: number | null;
                      gap_mm?: number | null; line: number; file: string | null }
type AddedRow = { name: string; pid?: number; result: string; why?: string;
                  contacts?: { like_pid: number | null; distance: number | null; covered_by_all: boolean; inherited: ContactCarry[]; inheritable: ContactCarry[];
                               review: { what: string; id: number | null; line: number | null; file: string | null; keyword?: string | null; why: string }[] }
                  velocity?: { inherited: boolean; from: number[]; keyword: string | null; set: number | null; why: string | null } }
type ApplyReport = { policy?: { rebind: string; shared_nodes: string; rebind_tol: number | null; new_part_contacts?: string; new_part_velocity?: string }; rebind?: RebindRow[]; shared?: SharedRow[]; added?: AddedRow[] }

const HOW_LABEL: Record<string, string> = { copy: '접촉을 베낌', set_add: '파트 세트에 더함', set_copy: '파트 세트를 베낌' }
const OTHER_LABEL: Record<string, string> = { part: 'PID', part_set: '파트 세트', part_set_exempt: '뺀 파트 세트', segment_set: '세그먼트 세트', shell_set: '셸 세트', node_set: '절점 세트', all: '모든 파트' }

function CarryList({ title, rows }: { title: string; rows: ContactCarry[] }) {
  if (!rows.length) return null
  return (
    <div>
      <div>{title} {rows.length}개</div>
      <ul className="pl-3">
        {rows.map((e, i) => (
          <li key={i}>
            <span className="font-mono">{e.type}</span> — {e.from !== null ? `CID ${e.from}` : 'CID 없음'}{e.how === 'copy' && e.to !== null ? ` → ${e.to}` : ''}
            {e.other_type ? ` · 상대 ${OTHER_LABEL[e.other_type] ?? e.other_type}${e.other !== null ? ` ${e.other}` : ''}` : ''} · {HOW_LABEL[e.how] ?? e.how}
            {e.set !== null ? ` ${e.set}${e.new_set !== null ? ` → ${e.new_set}` : ''}` : ''}{e.gap_mm != null ? ` · 상대에서 ${e.gap_mm.toPrecision(3)} mm 떨어짐` : ''} <span className="text-muted">({e.file ?? '주 덱'}:{e.line})</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function NewParts({ rows, inherit }: { rows: AddedRow[]; inherit: boolean }) {
  return (
    <div className="space-y-1" role="group" aria-label="새 파트의 접촉 목록">
      {rows.map((a, i) => (
        <div key={i} className="border-t border-border/50 pt-1 text-[11px]">
          <div>새 파트 {a.name}{a.pid ? ` · PID ${a.pid}` : ''} — {(a.result && RESULT[a.result]) ?? a.result}
            {a.contacts && a.contacts.like_pid !== null ? <span className="text-muted"> · 닮은 옛 파트 PID {a.contacts.like_pid}{a.contacts.distance !== null ? `(닮음 거리 ${a.contacts.distance.toFixed(3)})` : ''} — 후보입니다</span> : null}
          </div>
          {a.why && <div className="text-muted">{a.why}</div>}
          {a.contacts?.covered_by_all && <div className="text-muted">전체 접촉이 이미 품습니다 — 일반 접촉은 물려주지 않고, 묶음은 상대에 닿으면 물려줍니다.</div>}
          {a.contacts && <CarryList title="물려받은 접촉" rows={a.contacts.inherited} />}
          {a.contacts && <CarryList title={inherit ? '물려받지 못한 접촉(덱을 쓰지 않았습니다)' : '물려받을 수 있는 접촉(덱에는 넣지 않았습니다)'} rows={a.contacts.inheritable} />}
          {a.velocity && (a.velocity.inherited
            ? <div>초기 속도 — 맞닿은 이웃 PID {a.velocity.from.join(' · ')} 의 것을 <span className="font-mono">{a.velocity.keyword}</span>{a.velocity.set !== null ? ` (절점 세트 ${a.velocity.set})` : ''} 로 걸었습니다</div>
            : <div className="text-muted">초기 속도 — 걸지 않았습니다. {a.velocity.why}</div>)}
          {(a.contacts?.review.length ?? 0) > 0 && (
            <div className="text-warning">사람이 볼 것 {a.contacts!.review.length}개
              <ul className="pl-3">
                {a.contacts!.review.map((r, k) => <li key={k}><span className="font-mono">{r.what}</span>{r.id !== null ? ` ${r.id}` : ''}{r.keyword && !r.why.startsWith(r.keyword) ? ` ${r.keyword}` : ''} — {r.why}{r.line !== null ? ` (${r.file ?? '주 덱'}:${r.line})` : ''}</li>)}
              </ul>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

function RebindTable({ sessionId, report }: { sessionId: string; report: SessionFile }) {
  const q = useQuery({ queryKey: ['apply-report', sessionId, report.id, report.sha256], queryFn: () => sessionJsonFile<ApplyReport>(sessionId, report.id) })
  if (q.isLoading) return <Spinner />
  if (q.isError) return <QueryError error={q.error} onRetry={() => q.refetch()} what="적용 보고를 불러오지 못했습니다" />
  const r = q.data
  if (!r?.policy && !r?.rebind?.length && !r?.shared?.length && !r?.added?.length) return null
  return (
    <div className="space-y-1">
      {r.policy && <div className="text-muted">쓴 정책 — 다시 잇기 {POLICY[r.policy.rebind] ?? r.policy.rebind} · 나눠 쓰는 절점 {POLICY[r.policy.shared_nodes] ?? r.policy.shared_nodes}{r.policy.rebind_tol !== null ? ` · 허용 배수 ${r.policy.rebind_tol}` : ''}{r.policy.new_part_contacts ? ` · 새 파트의 접촉 ${POLICY[r.policy.new_part_contacts] ?? r.policy.new_part_contacts}` : ''}{r.policy.new_part_velocity ? ` · 새 파트의 초기 속도 ${POLICY[r.policy.new_part_velocity] ?? r.policy.new_part_velocity}` : ''}</div>}
      {(r.added?.length ?? 0) > 0 && <NewParts rows={r.added!} inherit={r.policy?.new_part_contacts === 'inherit'} />}
      {(r.rebind?.length ?? 0) > 0 && (
        <table className="w-full text-[11px]" aria-label="다시 이은 엔티티">
          <thead><tr className="text-muted text-left">
            <th className="font-normal">카드</th><th className="font-normal">PID</th><th className="font-normal">꼴</th><th className="font-normal">멤버 · 참조</th>
            <th className="font-normal">옮긴 거리(최대 / 허용)</th><th className="font-normal">못 이음</th>
          </tr></thead>
          <tbody>
            {r.rebind!.map((e, i) => (
              <tr key={i} className="border-t border-border/50">
                <td className="font-mono">{e.keyword}{e.id !== null ? ` ${e.id}` : ''}<div className="text-muted">{e.file ?? '주 덱'}:{e.line}</div></td>
                <td>{e.pid}</td><td>{e.kind}</td><td>{e.before} → {e.after}</td>
                <td className={e.max_mm > e.tol_mm ? 'text-danger' : ''}>{e.max_mm.toFixed(3)} / {e.tol_mm.toFixed(3)} mm</td>
                <td className={e.refused.length ? 'text-danger font-mono' : 'text-muted'}>{e.refused.length ? e.refused.join(', ') : '없음'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {(r.shared?.length ?? 0) > 0 && (
        <table className="w-full text-[11px]" aria-label="따라 옮긴 나눔 절점">
          <thead><tr className="text-muted text-left">
            <th className="font-normal">PID</th><th className="font-normal">나눈 절점</th><th className="font-normal">상대</th><th className="font-normal">이웃 요소</th>
            <th className="font-normal">뒤집힘</th><th className="font-normal">못 잼</th><th className="font-normal">최소 비</th>
          </tr></thead>
          <tbody>
            {r.shared!.map((e, i) => (
              <tr key={i} className="border-t border-border/50">
                <td>{e.pid}</td><td>{e.nodes}</td><td>{e.with.join(', ')}</td><td>{e.neighbours}</td>
                <td className={e.inverted ? 'text-danger' : ''}>{e.inverted}</td><td className={e.unchecked ? 'text-warning' : ''}>{e.unchecked}</td>
                <td>{e.min_ratio === null ? '—' : e.min_ratio.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

function Refusals({ sessionId }: { sessionId: string }) {
  const [cursor, setCursor] = useState<string | null>(null)
  const [stack, setStack] = useState<(string | null)[]>([])
  const q = useQuery({ queryKey: ['lineage', sessionId, 'refusals', cursor], queryFn: () => sessionLineage(sessionId, 'refusals', cursor) })
  if (q.isLoading) return <Spinner />
  if (q.isError) return <QueryError error={q.error} onRetry={() => q.refetch()} what="거절 줄을 불러오지 못했습니다" />
  const page = q.data?.refusals
  if (!page || !page.total) return <div className="text-muted">거절 줄이 없습니다.</div>
  return (
    <div className="space-y-1">
      <div className="text-muted">거절 줄 {page.total}개</div>
      <ul className="space-y-0.5">
        {page.items.map((r, i) => (
          <li key={`${cursor}-${i}`} className="font-mono text-[11px]"><span className="text-danger">{r.kind}</span>{r.pid ? ` · PID ${r.pid}` : ''} — {r.text}</li>
        ))}
      </ul>
      <div className="flex gap-2">
        <Button size="sm" disabled={!stack.length} onClick={() => { const prev = stack[stack.length - 1] ?? null; setStack(stack.slice(0, -1)); setCursor(prev) }}>앞 쪽</Button>
        <Button size="sm" disabled={!page.next_cursor} onClick={() => { setStack([...stack, cursor]); setCursor(page.next_cursor) }}>다음 쪽</Button>
      </div>
    </div>
  )
}

function Children({ sessionId }: { sessionId: string }) {
  const [cursor, setCursor] = useState<string | null>(null)
  const q = useQuery({ queryKey: ['lineage', sessionId, 'children', cursor], queryFn: () => sessionLineage(sessionId, 'children', cursor) })
  if (q.isLoading) return <Spinner />
  if (q.isError) return <QueryError error={q.error} onRetry={() => q.refetch()} what="파생 목록을 불러오지 못했습니다" />
  const page = q.data?.children
  if (!page?.items.length) return null
  return (
    <div className="space-y-1">
      <div className="text-muted">이 세션에서 지은 파생 {page.total}개</div>
      <ul className="space-y-0.5">
        {page.items.map((c) => (
          <li key={c.session_id} className="flex flex-wrap items-center gap-2">
            <Link to={`/sessions/${c.session_id}`} className="text-primary hover:underline">{c.name}</Link>
            {c.plan_key && <span className="font-mono text-muted">{c.plan_key}</span>}
            {c.kind === 'app' && <span className="text-muted">{[c.app, c.item, c.revision].filter(Boolean).join(' · ')}</span>}
            {c.state && <Badge tone={c.state === 'draft' ? 'canceled' : 'default'}>{STATE_LABEL[c.state] ?? c.state}</Badge>}
            {c.job_state && <Badge tone={JOB_TONE[c.job_state]}>{JOB_LABEL[c.job_state] ?? c.job_state}</Badge>}
            {c.head && <Badge tone="succeeded" title="같은 앞 세션 · 같은 새 판에서 적용이 끝난 가장 늦은 확정 파생 — 다음 판의 원천">계보의 머리</Badge>}
          </li>
        ))}
      </ul>
      {page.next_cursor && <Button size="sm" onClick={() => setCursor(page.next_cursor)}>다음 쪽</Button>}
    </div>
  )
}

function DeriveForm({ session }: { session: SessionSummary }) {
  const nav = useNavigate()
  const qc = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const [picked, setPicked] = useState<File[]>([])
  const [opts, setOpts] = useState<DeriveOpts>({ rebind: 'refuse', shared_nodes: 'refuse', new_part_contacts: 'report', new_part_velocity: 'report' })
  const [err, setErr] = useState<string | null>(null)
  const plan = picked.find((f) => f.name === 'plan.json') ?? picked.find((f) => f.name.toLowerCase().endsWith('.json'))
  const companions = picked.filter((f) => f !== plan)
  const go = useMutation({
    mutationFn: () => deriveSession(session.id, plan as File, companions, {
      ...opts,
      // 기본값(refuse · report)은 보내지 않는다 — 바이너리 기본값이고, 옵션 칸을 모르는 판에서도 그대로 돈다
      rebind: opts.rebind === 'refuse' ? undefined : opts.rebind,
      shared_nodes: opts.shared_nodes === 'refuse' ? undefined : opts.shared_nodes,
      new_part_contacts: opts.new_part_contacts === 'report' ? undefined : opts.new_part_contacts,
      new_part_velocity: opts.new_part_velocity === 'report' ? undefined : opts.new_part_velocity,
    }),
    onSuccess: (r) => {
      setErr(null)
      qc.invalidateQueries({ queryKey: ['lineage', session.id] })
      nav(`/sessions/${r.session_id}?tab=revision`)
    },
    onError: (e) => setErr(deriveError(e)),
  })
  const add = (list: FileList | null) => { if (list) setPicked((cur) => [...cur.filter((f) => !Array.from(list).some((n) => n.name === f.name)), ...Array.from(list)]) }
  return (
    <div className="space-y-2 border-t border-border/60 pt-2">
      <div className="font-medium">이월 묶음으로 파생 짓기</div>
      <div className="text-muted">StepForge 이월 계획(plan.json)과 동반 파일(field_*.bin · fragment_*.k · section_*.k)을 함께 고르거나 끌어 놓으십시오. 새 세션을 지어
        묶음을 대조하고 적용 잡을 겁니다 — 이 세션은 바뀌지 않습니다.</div>
      <div
        role="button" tabIndex={0} aria-label="이월 묶음 파일 고르기"
        className="border border-dashed border-border rounded p-3 text-center cursor-pointer hover:bg-muted/5"
        onClick={() => input.current?.click()}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') input.current?.click() }}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); add(e.dataTransfer.files) }}
      >
        <Upload size={14} className="inline mr-1" aria-hidden />
        {picked.length ? `${picked.length}개 — 계획 ${plan?.name ?? '없음'} · 동반 ${companions.length}개` : '여기에 끌어 놓거나 눌러 고르십시오'}
      </div>
      <input ref={input} type="file" multiple className="hidden" onChange={(e) => { add(e.target.files); e.target.value = '' }} />
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-1">다시 잇기
          <Select value={opts.rebind} onChange={(e) => setOpts({ ...opts, rebind: e.target.value as DeriveOpts['rebind'] })} className="w-auto text-xs" aria-label="다시 잇기 정책">
            <option value="refuse">거절(기본)</option>
            <option value="geometric">자리로 잇기</option>
          </Select>
        </label>
        <label className="flex items-center gap-1">나눠 쓰는 절점
          <Select value={opts.shared_nodes} onChange={(e) => setOpts({ ...opts, shared_nodes: e.target.value as DeriveOpts['shared_nodes'] })} className="w-auto text-xs" aria-label="나눠 쓰는 절점 정책">
            <option value="refuse">거절(기본)</option>
            <option value="follow">따라 옮기기</option>
          </Select>
        </label>
        <label className="flex items-center gap-1">새 파트의 접촉
          <Select value={opts.new_part_contacts} onChange={(e) => setOpts({ ...opts, new_part_contacts: e.target.value as DeriveOpts['new_part_contacts'] })} className="w-auto text-xs" aria-label="새 파트의 접촉 정책">
            <option value="report">알리기만(기본)</option>
            <option value="inherit">닮은 옛 파트에서 물려받기</option>
          </Select>
        </label>
        <label className="flex items-center gap-1">새 파트의 초기 속도
          <Select value={opts.new_part_velocity} onChange={(e) => setOpts({ ...opts, new_part_velocity: e.target.value as DeriveOpts['new_part_velocity'] })} className="w-auto text-xs" aria-label="새 파트의 초기 속도 정책">
            <option value="report">알리기만(기본)</option>
            <option value="inherit">맞닿은 이웃에서 물려받기</option>
          </Select>
        </label>
        <Input value={opts.dev_rev ?? ''} onChange={(e) => setOpts({ ...opts, dev_rev: e.target.value || undefined })} placeholder={`단계(비우면 ${session.dev_rev ?? '앞 세션 것'})`} aria-label="파생 세션 단계" className="w-36 text-xs" />
      </div>
      {opts.new_part_contacts === 'inherit' && <div className="text-warning">닮은 옛 파트는 판정이 아니라 후보입니다 — 파생을 지은 뒤 새 파트 줄의 물려받은 접촉을 확인하십시오. 점용접 · 볼트 · 강체 묶음, 닿았는데 접촉이 없는 옛 파트, 새 파트가 빠진 카드(초기 속도 등)는 짓지 않고 목록으로 알립니다.</div>}
      {opts.new_part_velocity === 'inherit' && <div className="text-muted">이웃들의 초기 속도가 서로 다르거나 정할 수 없으면 걸지 않고 새 파트 줄에 까닭을 적습니다.</div>}
      {opts.rebind === 'geometric' && <div className="text-warning">자리로 잇기는 바꿔 넣거나 지우는 파트를 가리키는 세트 · 접촉 · 구속을 거리 안의 새 메시에 잇습니다 — 거리를 넘은 줄은 거절로 남습니다.</div>}
      <Button size="sm" variant="primary" disabled={!plan || go.isPending} onClick={() => go.mutate()}>
        {go.isPending ? <Spinner /> : <><GitFork size={13} /> 파생 짓기</>}
      </Button>
      {err && <div role="alert" className="text-danger whitespace-pre-line">{err}</div>}
    </div>
  )
}

export function RevisionFollowPanel({ session, files = [], readOnly }: { session: SessionSummary; files?: SessionFile[]; readOnly?: boolean }) {
  const q = useQuery({
    queryKey: ['lineage', session.id, 'summary'],
    queryFn: () => sessionLineage(session.id, 'summary'),
    // 적용 잡이 도는 동안은 몇 초마다 다시 읽는다(끝나면 멈춘다)
    refetchInterval: (query) => (['queued', 'running'].includes(query.state.data?.job?.state ?? '') ? 3000 : false),
  })
  const [showRefusals, setShowRefusals] = useState(false)
  const d = q.data
  const df = d?.derived_from
  // 적용 보고(apply_carryover_plan 의 산출) — 인클루드 덱이면 job 은 펼침 잡을 가리키므로 잡 id 가 아니라 이름 · 종류로 찾는다
  const report = df ? files.find((f) => f.kind === 'output' && f.filename.endsWith('_carryover.json')) : undefined
  return (
    <Card>
      <CardHeader className="font-medium text-sm flex items-center gap-2"><GitFork size={14} className="text-primary" aria-hidden /> 개정 따라가기</CardHeader>
      <CardBody className="space-y-3 text-xs">
        {q.isLoading && <Spinner />}
        {q.isError && <QueryError error={q.error} onRetry={() => q.refetch()} what="계보를 불러오지 못했습니다" />}
        {d && df && (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span>{df.kind === 'setdeck' ? '원본 세션' : '앞 세션'} <SessionLink id={df.session_id} /></span>
              {df.plan_key && df.kind !== 'setdeck' && <span className="text-muted">계획 <span className="font-mono">{df.plan_key}</span></span>}
              {df.state && <Badge tone={df.state === 'draft' ? 'canceled' : 'default'}>{STATE_LABEL[df.state] ?? df.state}</Badge>}
              {d.job && <Badge tone={JOB_TONE[d.job.state]}>{JOB_LABEL[d.job.state] ?? d.job.state}</Badge>}
            </div>
            {df.kind === 'app' ? <AppOrigin d={session.derived_from?.kind === 'app' ? session.derived_from : df} sessionId={session.id} />
              : df.kind === 'setdeck' ? <div className="text-muted">원본 덱에서 자리마다 상세를 켜 지은 덱입니다 — 무엇이 켜졌는지는 「세트 상세」 에 있습니다{df.at && ` · ${fmtDate(df.at)}`}</div>
              : <div className="text-muted">새 판 과제 {df.step_forge_project ?? '—'}{df.at && ` · ${fmtDate(df.at)}`}</div>}
            {d.job?.detail && <div className="text-danger whitespace-pre-line">{d.job.detail}</div>}
            {d.head_session_id === session.id && <div className="text-success">이 세션이 계보의 머리입니다 — 다음 판의 원천입니다.</div>}
            {d.head_session_id && d.head_session_id !== session.id && (
              <div className="text-warning">같은 개정의 머리는 다른 파생입니다 — <SessionLink id={d.head_session_id} /></div>
            )}
            <AttachmentReview sessionId={session.id} />
            <Summary data={d} />
            {report && <RebindTable sessionId={session.id} report={report} />}
            {(d.summary?.refusals && Object.keys(d.summary.refusals).length > 0) || d.summary?.truncated ? (
              showRefusals ? <Refusals sessionId={session.id} /> : <Button size="sm" onClick={() => setShowRefusals(true)}>거절 줄 보기</Button>
            ) : null}
          </div>
        )}
        {d && !df && <div className="text-muted">다른 세션에서 이어진 세션이 아닙니다.</div>}
        {d && d.children_total > 0 && <Children sessionId={session.id} />}
        <div className="text-muted">이 덱을 부품 앱에서 고쳐 왔으면 <Link to={`/sessions?new=1&source=${session.id}`} className="text-primary hover:underline">돌려받은 덱 올리기</Link> 로 새 세션을 만드십시오 — 이 세션은 그대로 두고, 새 세션의 「덱 비교」 가 둘을 저절로 견줍니다.</div>
        {!readOnly && <DeriveForm session={session} />}
      </CardBody>
    </Card>
  )
}
