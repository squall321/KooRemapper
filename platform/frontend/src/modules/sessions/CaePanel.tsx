// 리포트에 실은 해석 온톨로지(후처리 꾸러미 — 파트 판정 · 하중 경로 상위 · 경고 · 코어 다리)를 보이고 꾸러미를 붙이는 칸
import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, Check, Link2, Network, Trash2, Upload } from 'lucide-react'

import {
  attachCae, confirmCaeBridge, removeCaeBridge, reportCae,
  type CaeBridgeCandidate, type CaeBridgeLine, type CaeBridges, type CaeLoadPath, type CaePart,
} from '@/shared/api/endpoints'
import { Badge, Button, Spinner } from '@/shared/ui/ui'
import { errorMessage } from '@/shared/api/client'
import { identityLabel } from './caseIdentity'

const TOP = 8

function fmt(n: number | null | undefined, d = 1): string {
  return n == null ? '—' : Number(n).toFixed(d)
}

/** 해석 온톨로지 칸 — 후처리(KooD3plotReader)가 리포트 곁에 낸 꾸러미를 캠페인 수준으로 실은 것(사용자 결정 10-31 (가)).
 *
 *  여기 보이는 파트 판정 · 하중 경로가 리포트를 건너는 질의(`/cae/parts` · `/cae/load-paths` · MCP find_cae_*)가
 *  찾는 바로 그 행이다. 안 실었으면 한 줄로 말하고 붙이는 길을 준다 — 조용히 없어지면 "왜 못 찾나" 를 알 수 없다.
 */
// readOnly — 공유받은 세션(같은 그룹 보기): 꾸러미 붙이기 단추를 그리지 않는다(리포트 주인만). 다리 확정 · 지우기 단추는 readOnly 와
// 상관없이 서버의 can_edit_bridges 그대로다 — 공유 보기로 연 시스템 관리자도 된다(서버 관문과 같은 자리)
export function CaePanel({ reportId, readOnly = false }: { reportId: string; readOnly?: boolean }) {
  const qc = useQueryClient()
  const inputRef = useRef<HTMLInputElement>(null)
  const [all, setAll] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)

  const view = useQuery({ queryKey: ['report-cae', reportId], queryFn: () => reportCae(reportId) })
  const attach = useMutation({
    mutationFn: (f: File) => attachCae(reportId, f),
    onSuccess: (r) => {
      setErr(null)
      setNote(r.already ? '이미 실은 꾸러미다 — 바뀐 것이 없다' : null)
      qc.invalidateQueries({ queryKey: ['report-cae', reportId] })
    },
    // 깨져도 다시 읽는다 — 실렸는지 모르는 끝(굳히다 깨짐)이거나 그사이 다른 붙이기가 굳었을 수 있다. 예전엔 옛 보기를 그대로 두었다(다음 판
    // 목록 11-15 — 다리 확정 · 지우기의 거절은 b7a34586 부터 다시 읽는다)
    onError: (e) => {
      setNote(null)
      setErr(errorMessage(e))
      qc.invalidateQueries({ queryKey: ['report-cae', reportId] })
    },
  })

  if (view.isLoading) return <div className="text-xs text-muted"><Spinner /> 해석 온톨로지 확인…</div>
  if (view.isError) {
    return (
      <div className="flex items-center gap-1.5 text-xs text-danger">
        <AlertTriangle size={13} /> 해석 온톨로지를 읽지 못했다 — {errorMessage(view.error)}
      </div>
    )
  }
  const d = view.data
  if (!d) return null

  const picker = readOnly ? null : (
    <>
      <input ref={inputRef} type="file" accept=".json,application/json" className="hidden"
             onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) attach.mutate(f) }} />
      <Button size="sm" variant="ghost" disabled={attach.isPending} onClick={() => inputRef.current?.click()}>
        {attach.isPending ? <Spinner /> : <Upload size={13} />} {d.loaded ? '꾸러미 다시 싣기' : '꾸러미 붙이기'}
      </Button>
    </>
  )
  const msgs = (
    <>
      {err && <div className="text-xs text-danger">{err}</div>}
      {note && <div className="text-xs text-muted">{note}</div>}
    </>
  )

  if (!d.loaded) {
    return (
      <div className="space-y-1">
        <div className="flex items-center gap-2 flex-wrap text-xs text-muted">
          <Network size={13} /> 해석 온톨로지 없음 — 후처리 꾸러미(&lt;리포트 이름&gt;.ontology.json)를 붙이면 파트 판정 · 하중 경로를 리포트를 건너 찾을 수 있다
          {picker}
        </div>
        {msgs}
      </div>
    )
  }

  const s = d.summary
  // 값이 어휘 단위로 바뀌지 않았으면(values_normalized=false) 단위 표시를 붙이지 않는다 — 모델 단위 그대로라 MPa · N 이 거짓말이 된다
  const raw = d.campaign?.values_normalized === false
  const u = (unit: string) => (raw ? '' : ` (${unit})`)
  const more = d.parts.length > TOP || d.load_paths.length > TOP
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 flex-wrap text-xs">
        <span className="flex items-center gap-1.5 text-sm font-medium"><Network size={14} /> 해석 온톨로지</span>
        <span className="text-muted">
          어휘 {s.vocabulary?.version ?? '?'} · 파트 {d.parts.length} · 하중 경로 {d.load_paths.length} · 접촉 {d.contacts.length} · 소견 {d.findings.length}
          {s.runs && ` · 런 ${s.runs.matched}/${s.runs.package} 맞음`}
        </span>
        {picker}
      </div>
      {raw && (
        <div className="flex items-center gap-1.5 text-xs text-warning">
          <AlertTriangle size={13} /> 값이 어휘 단위로 바뀌지 않았다 — 모델 단위({d.campaign?.unit_system ?? '?'}) 그대로다
          {d.campaign?.unit_note ? ` · ${d.campaign.unit_note}` : ''}
        </div>
      )}
      {(s.warnings ?? []).map((w, i) => (
        <div key={i} className="flex items-center gap-1.5 text-xs text-warning"><AlertTriangle size={13} /> {w}</div>
      ))}
      {msgs}
      <PartTable parts={all ? d.parts : d.parts.slice(0, TOP)} u={u} />
      <PathTable paths={all ? d.load_paths : d.load_paths.slice(0, TOP)} u={u} />
      {more && (
        <button className="text-xs text-primary" onClick={() => setAll(!all)}>
          {all ? `위 ${TOP}개씩만` : '전부 보기'}
        </button>
      )}
      {d.bridges && <BridgeSection reportId={reportId} b={d.bridges} editable={d.can_edit_bridges === true} />}
    </div>
  )
}

const REL: Record<string, string> = { maps_to: '부품', indicates: '고장모드', follows_method: '해석 방법' }
// 코어 끝의 처지(dst_state — 과제 task_state 와 같은 낱말). 살아 있지 않은 끝의 선은 남는다 — 사람이 본다
const END_STATE: Record<string, string> = {
  merged: '허브에서 합쳐짐', moved: '허브가 다른 타입으로 옮김', gone: '허브에서 사용 안 함', hidden: '이 자격으로 안 보임',
  renamed: '허브가 key 를 바꿈(다음 받기가 옮긴다)', unknown: '거울에 없음',
}

/** 다리 쓰기 거절 — 상태로 무엇이 막혔는지 먼저 말한다(403 권한 · 404 없음 · 409 충돌 · 422 받지 않음). 글은 서버가 준 까닭 그대로. */
function bridgeError(e: unknown): string {
  const st = (e as { response?: { status?: number } } | null)?.response?.status
  const why = errorMessage(e)
  const head = { 403: '권한 없음', 404: '찾을 수 없음', 409: '충돌', 422: '받지 않음' }[st ?? 0]
  return head ? `${head} — ${why}` : why
}

/** 코어 다리(core-link SRC-08) — 해석 파트 → 코어 부품 · 소견 → 고장모드 · 캠페인 → 해석 방법.
 *
 *  규칙 선은 부르는 글이 살아 있는 코어 객체 하나와 글자 그대로 맞을 때 저절로 서고, 정확히 하나로 안 맞은 것은 후보로만 온다 —
 *  **고르지 않는다**(짐작으로 이으면 틀려도 그럴듯하다). 사람이 후보를 확정하면 사람 선이 되고(다시 붙여도 남는다), 사람 선은 여기서
 *  지운다(규칙 선은 지우지 않는다 — 다시 지으면 다시 선다). 확정 · 지우기는 리포트 주인 · 시스템 관리자만(`editable` — 서버
 *  `can_edit_bridges` 그대로. 공유 보기로 연 시스템 관리자도 단추를 받는다 — 예전엔 공유 보기면 단추를 숨겨 관리자가 「주인 · 관리자만」
 *  안내만 봤다). 거절되면 까닭을 보이고 보기를 다시 읽는다(보기가 낡아 거절됐을 수 있다).
 */
function BridgeSection({ reportId, b, editable }: { reportId: string; b: CaeBridges; editable: boolean }) {
  const qc = useQueryClient()
  const [err, setErr] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [all, setAll] = useState(false)
  const reread = () => qc.invalidateQueries({ queryKey: ['report-cae', reportId] })
  const refused = (e: unknown) => { setNote(null); setErr(bridgeError(e)); reread() }

  const confirm = useMutation({
    mutationFn: (v: { src_key: string; dst_key: string; dst_type: string }) => confirmCaeBridge(reportId, v),
    onSuccess: (r) => {
      setErr(null)
      const pair = `${r.line.src_key} → ${r.line.dst_label ?? r.line.dst_key}`
      setNote(r.already ? `이미 이은 사람 선이다 — ${pair}${r.relabeled ? ` (부르는 이름을 「${r.relabeled.now}」 로 맞췄다)` : ''}`
        : `사람 선을 확정했다 — ${pair}${r.replaced_rule?.length ? ` (규칙 선 ${r.replaced_rule.join(', ')} 는 빠졌다)` : ''}`)
      reread()
    },
    onError: refused,
  })
  const remove = useMutation({
    mutationFn: (l: CaeBridgeLine) => removeCaeBridge(reportId, l.src_key, l.dst_key),
    onSuccess: (r) => {
      setErr(null)
      setNote(`사람 선을 지웠다 — ${r.was.src_key} → ${r.was.dst_key}${r.was_stale ? ' (끊긴 사람 선)' : ''}`)
      reread()
    },
    onError: refused,
  })
  const busy = confirm.isPending || remove.isPending

  if ('error' in b) {
    return (
      <div className="flex items-center gap-1.5 text-xs text-warning">
        <AlertTriangle size={13} /> 코어 다리를 보지 못했다 — {b.error}
      </div>
    )
  }
  const c = b.counts
  const drop = (l: CaeBridgeLine) => {
    if (window.confirm(`사람 선 ${l.src_key} → ${l.dst_label ?? l.dst_key} 를 지웁니다. 이름이 글자 그대로 맞으면 규칙 선으로 다시 섭니다.`)) {
      remove.mutate(l)
    }
  }
  const lines = all ? b.lines : b.lines.slice(0, TOP)
  const cands = all ? b.candidates : b.candidates.slice(0, TOP)
  const more = b.lines.length > TOP || b.candidates.length > TOP

  return (
    <div className="space-y-1.5">
      <div className="flex items-center gap-2 flex-wrap text-xs">
        <span className="flex items-center gap-1.5 text-sm font-medium"><Link2 size={14} /> 코어 다리</span>
        <span className="text-muted">
          규칙 {c.rule} · 사람 {c.human} · 후보 {c.candidates} · 못 붙임 {c.unmatched + c.unnamed}
          {c.stale ? ` · 끊긴 사람 선 ${c.stale}` : ''}{c.renamed ? ` · 이름 바뀐 사람 선 ${c.renamed}` : ''}
        </span>
        {!editable && (b.candidates.length > 0 || c.human + c.stale > 0) && (
          <span className="text-muted">— 확정 · 지우기는 리포트 주인 · 시스템 관리자만</span>
        )}
      </div>
      {(c.notes ?? []).map((n, i) => <div key={i} className="text-xs text-muted">{n}</div>)}
      {b.drift && (
        <div className="flex items-center gap-1.5 text-xs text-warning"><AlertTriangle size={13} /> {b.drift.note}</div>
      )}
      {err && <div className="text-xs text-danger">{err}</div>}
      {note && <div className="text-xs text-muted">{note}</div>}

      {lines.length > 0 && (
        <LineTable title="이은 선" lines={lines} editable={editable} busy={busy} onRemove={drop} />
      )}
      {b.stale.length > 0 && (
        <LineTable title="끊긴 사람 선 — 가리키던 해석 객체가 다시 반입에서 사라졌다(지우지 않으면 남는다)"
                   lines={b.stale} editable={editable} busy={busy} onRemove={drop} />
      )}
      {cands.length > 0 && (
        <Candidates items={cands} editable={editable} busy={busy}
                    onPick={(cd, key) => confirm.mutate({ src_key: cd.src_key, dst_key: key, dst_type: cd.dst_type })} />
      )}
      {more && (
        <button className="text-xs text-primary" onClick={() => setAll(!all)}>
          {all ? `다리 위 ${TOP}개씩만` : '다리 전부 보기'}
        </button>
      )}
    </div>
  )
}

/** 이은 선(규칙 · 사람) — 사람 선만 지울 수 있다. 코어 끝이 살아 있지 않으면 그 처지(dst_state — 합쳐짐 · 옮김 · 사용 안 함 …) ·
 *  그만 씀이면 표시한다. 사람 선의 메모는 쓴 사람 ·
 *  시스템 관리자에게만 오고(서버가 가린다), 가린 메모는 「메모 가림」 으로만 띄운다. */
function LineTable({ title, lines, editable, busy, onRemove }: {
  title: string; lines: CaeBridgeLine[]; editable: boolean; busy: boolean; onRemove: (l: CaeBridgeLine) => void
}) {
  return (
    <div className="overflow-x-auto">
      <div className="text-xs text-muted mb-1">{title}</div>
      <table className="w-full text-[11px]">
        <thead className="text-muted">
          <tr className="text-left">
            <th className="py-1 pr-2">해석 객체</th>
            <th className="py-1 px-2">코어</th>
            <th className="py-1 px-2">근거</th>
            {editable && <th className="py-1 px-2" />}
          </tr>
        </thead>
        <tbody>
          {lines.map((l) => (
            <tr key={`${l.relation}|${l.src_key}|${l.dst_key}`} className="border-t border-border">
              <td className="py-1 pr-2 truncate max-w-[200px]" title={l.src_key}>
                {l.src_label || l.src_key}
                {l.renamed_from != null && (
                  <span className="text-warning" title="확정 때 부르던 이름과 지금 이름이 다르다 — 같은 것인지 본다">
                    {' '}(확정 때 「{l.renamed_from}」)
                  </span>
                )}
              </td>
              <td className="py-1 px-2 truncate max-w-[220px]" title={l.dst_key}>
                <span className="text-muted">{REL[l.relation] ?? l.relation} </span>{l.dst_label ?? l.dst_key}
                {l.dst_active === false && (
                  <span className="text-danger"> · {END_STATE[l.dst_state ?? ''] ?? '허브에서 사용 안 함'}</span>
                )}
                {l.dst_deprecated && <span className="text-warning"> · 그만 씀</span>}
              </td>
              <td className="py-1 px-2 whitespace-nowrap"
                  title={l.basis === 'human' ? (l.note ?? (l.note_hidden ? '메모 가림' : ''))
                    : (l.matched_text ? `「${l.matched_text}」 이 글자 그대로 맞았다` : '')}>
                {l.basis === 'human' ? (
                  <><Badge tone="running">사람</Badge>
                    {l.decided_by && <span className="text-muted"> {l.decided_by}</span>}
                    {l.decided_at && <span className="text-muted"> · {new Date(l.decided_at).toLocaleDateString()}</span>}</>
                ) : (
                  <><Badge>규칙</Badge>{l.matched_by && <span className="text-muted"> {l.matched_by}</span>}</>
                )}
              </td>
              {editable && (
                <td className="py-1 px-2 text-right">
                  {l.basis === 'human' && (
                    <Button size="sm" variant="ghost" disabled={busy} onClick={() => onRemove(l)} title="사람 선 지우기">
                      <Trash2 size={13} /> 지우기
                    </Button>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** 후보 — 정확히 하나로 안 맞은 해석 객체와 고를 코어 객체. 고르지 않는다 — 까닭을 함께 띄우고 사람이 확정한다. 우리 별칭의 끝이
 *  지워졌거나 받은 적 없는 짝(`dst_state`)은 까닭만 보인다 — 거울에 살아 있는 것에만 확정된다(별칭을 고친다). */
function Candidates({ items, editable, busy, onPick }: {
  items: CaeBridgeCandidate[]; editable: boolean; busy: boolean; onPick: (c: CaeBridgeCandidate, key: string) => void
}) {
  return (
    <div className="space-y-1">
      <div className="text-xs text-muted">후보 — 정확히 하나로 안 맞았다(선이 아니다 — 사람이 고른다)</div>
      {items.map((cd) => (
        <div key={cd.src_key} className="border-t border-border pt-1 text-[11px]">
          <div>
            {cd.src_label || cd.src_key} <span className="text-muted">「{cd.name}」 → {REL[cd.relation] ?? cd.relation}</span>
          </div>
          {cd.options.map((o) => (
            <div key={o.key} className="flex items-center gap-2 pl-3">
              <span className="truncate max-w-[220px]" title={o.key}>{o.label || o.key}</span>
              <span className="text-muted truncate">{o.why}</span>
              {/* 우리 별칭의 끝이 사라진 짝(dst_state)은 확정할 수 없다 — 단추 없이 까닭만 */}
              {editable && !o.dst_state && (
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => onPick(cd, o.key)} title="이 짝을 사람 선으로 확정">
                  <Check size={13} /> 확정
                </Button>
              )}
            </div>
          ))}
          {cd.more ? <div className="pl-3 text-muted">외 {cd.more}개 — 목록에 없는 짝은 ontology_find 로 찾아 확정한다</div> : null}
        </div>
      ))}
    </div>
  )
}

/** 파트 판정 — 위험한 것부터(서버가 판정 · 최소 안전율 · 최대 응력 순으로 매겨 준다). */
function PartTable({ parts, u }: { parts: CaePart[]; u: (unit: string) => string }) {
  if (!parts.length) return null
  return (
    <div className="overflow-x-auto">
      <div className="text-xs text-muted mb-1">파트 판정 (위험한 것부터)</div>
      <table className="w-full text-[11px]">
        <thead className="text-muted">
          <tr className="text-left">
            <th className="py-1 pr-2">파트</th>
            <th className="py-1 px-2">판정</th>
            <th className="py-1 px-2 text-right">최소 안전율</th>
            <th className="py-1 px-2 text-right">최대 σvm{u('MPa')}</th>
            <th className="py-1 px-2">그 런 (각도/위치)</th>
          </tr>
        </thead>
        <tbody>
          {parts.map((p) => (
            <tr key={p.key} className="border-t border-border">
              <td className="py-1 pr-2 truncate max-w-[220px]" title={p.label}>
                {p.label}{p.part_id != null && <span className="text-muted"> · {p.part_id}</span>}
              </td>
              <td className="py-1 px-2">
                {p.severity && (
                  <Badge tone={p.severity === 'CRITICAL' ? 'failed' : p.severity === 'WARNING' ? 'canceled' : 'default'}>
                    {p.severity}
                  </Badge>
                )}
              </td>
              <td className="py-1 px-2 text-right">
                {fmt(p.min_safety_factor, 2)}
                {p.safety_factor_complete === false && <span className="text-muted" title="안전율을 모든 런에서 재지 못했다">*</span>}
              </td>
              <td className="py-1 px-2 text-right">{fmt(p.worst_von_mises)}</td>
              <td className="py-1 px-2 truncate max-w-[160px]">
                {p.worst_von_mises_run_case ? identityLabel(p.worst_von_mises_run_identity, p.worst_von_mises_run_case) : '—'}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** 하중 경로 — 충격량 큰 것부터. 맞닿은 비율은 런 가운데 두 파트가 실제로 힘을 주고받은 몫이다. */
function PathTable({ paths, u }: { paths: CaeLoadPath[]; u: (unit: string) => string }) {
  if (!paths.length) return null
  return (
    <div className="overflow-x-auto">
      <div className="text-xs text-muted mb-1">하중 경로 (충격량 큰 것부터)</div>
      <table className="w-full text-[11px]">
        <thead className="text-muted">
          <tr className="text-left">
            <th className="py-1 pr-2">파트 ↔ 파트</th>
            <th className="py-1 px-2 text-right">맞닿은 비율</th>
            <th className="py-1 px-2 text-right">최대 충격량{u('N·s')}</th>
            <th className="py-1 px-2 text-right">최대 힘{u('N')}</th>
          </tr>
        </thead>
        <tbody>
          {paths.map((p) => (
            <tr key={p.key} className="border-t border-border">
              <td className="py-1 pr-2 truncate max-w-[260px]" title={p.label}>
                {p.part_a_name ?? '?'} <span className="text-muted">↔</span> {p.part_b_name ?? '?'}
              </td>
              <td className="py-1 px-2 text-right">
                {p.engage_ratio == null ? '—' : `${Math.round(p.engage_ratio * 100)}%`}
                {p.n_runs_engaged != null && <span className="text-muted"> ({p.n_runs_engaged})</span>}
              </td>
              <td className="py-1 px-2 text-right">{fmt(p.impulse_max, 3)}</td>
              <td className="py-1 px-2 text-right">{fmt(p.peak_force_max, 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
