// 리포트가 어느 과제의 어느 **개발 개정**인가 — 어긋남을 보여 주고 사람이 확정한다
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, Check, GitBranch, GitMerge, Info, Unlink } from 'lucide-react'

import {
  clearReportUnlink, compareTaskRevisions, moveMergedTask, ontologyState, reportRevision, setReportRevision,
  unlinkReportRevision, type RevisionCandidate, type TaskState,
} from '@/shared/api/endpoints'
import { Badge, Button, Input, Spinner } from '@/shared/ui/ui'
import { errorMessage } from '@/shared/api/client'
import { useAuth } from '@/shared/auth/AuthContext'
import { SEVERITY_LABEL, label } from '@/shared/lib/labels'
import { QueryError } from '@/shared/components/QueryError'

/** 개정 패널.
 *
 *  ★**이 패널이 없으면 설계가 사라진다.** 서버는 `eng_meta` 와 이어진 개정이 다를 때
 *  조용히 맞추지 않고 `mismatch` 로 말한다 — 그 말을 받아 보여 주는 자리가 화면이다.
 *  보여 주지 않으면 서버가 "말했다" 는 사실에 아무 의미가 없다.
 *
 *  그리고 **후보를 고르지 않는다.** 근거를 함께 띄우고 사람이 누른다 — 짐작으로 붙이면
 *  틀려도 그럴듯하고, 그럴듯한 오류는 몇 달 뒤 결과를 비교할 때 발견된다.
 */
export function RevisionPanel({ reportId }: { reportId: string }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [task, setTask] = useState('')
  const [code, setCode] = useState('')
  const [err, setErr] = useState<string | null>(null)

  // ★기능이 꺼져 있으면 **없어진다**(포탈 옵션이 정한다). 상태는 한 번만 받아 공유한다.
  const feat = useQuery({ queryKey: ['ontology-state'], queryFn: ontologyState, staleTime: 60_000 })
  const on = feat.data?.enabled === true

  const info = useQuery({
    queryKey: ['report-revision', reportId],
    queryFn: () => reportRevision(reportId),
    enabled: on,        // 꺼져 있으면 **부르지도 않는다** — 409 를 받아 숨기는 것과 다르다
  })

  // 폼을 닫은 채 누르는 두 단추(연결 끊기 · 자동 잇기 다시 허용)의 거절 — 까닭을 보이고 보기를 다시 읽는다(보기가 낡아 거절된 것일 수
  // 있다 — 다른 창에서 이미 끊었거나 기록을 지웠다). 예전에는 까닭을 폼 안에만 그려 폼이 닫혀 있으면 아무것도 안 보였다(재검토 11-15)
  const refused = (e: unknown) => {
    setErr(errorMessage(e))
    qc.invalidateQueries({ queryKey: ['report-revision', reportId] })
  }

  const drop = useMutation({
    mutationFn: () => unlinkReportRevision(reportId),
    onSuccess: () => {
      setErr(null)
      qc.invalidateQueries({ queryKey: ['report-revision', reportId] })
      qc.invalidateQueries({ queryKey: ['task-revisions'] })
    },
    onError: refused,
  })

  // 사람이 끊은 기록 지우기(11-11) — 지우면 자동 잇기가 이 리포트를 다시 본다(서버가 바로 한 번 돈다)
  const clear = useMutation({
    mutationFn: () => clearReportUnlink(reportId),
    onSuccess: () => {
      setErr(null)
      qc.invalidateQueries({ queryKey: ['report-revision', reportId] })
      qc.invalidateQueries({ queryKey: ['task-revisions'] })
    },
    onError: refused,
  })

  const save = useMutation({
    mutationFn: () => setReportRevision(reportId, { task_key: task.trim(), code: code.trim() }),
    onSuccess: () => {
      setErr(null)
      setOpen(false)
      qc.invalidateQueries({ queryKey: ['report-revision', reportId] })
      qc.invalidateQueries({ queryKey: ['task-revisions'] })
    },
    onError: (e) => setErr(errorMessage(e)),
  })

  if (feat.isLoading) return null
  if (!on) return null          // 꺼짐 — 조용히 없어진다(그것이 「없어져야」의 뜻이다)
  if (info.isLoading) return <div className="text-xs text-muted"><Spinner /> 개정 확인…</div>
  // ★꺼짐과 **고장**을 같은 모양으로 만들지 않는다. 기능이 켜져 있는데 못 읽었으면
  //   사라지지 않고 **말한다** — 조용히 사라지면 "왜 안 보이나" 를 아무 데서도 알 수 없다.
  if (info.isError) {
    return (
      <div className="flex items-center gap-1.5 text-xs text-danger">
        <AlertTriangle size={13} /> 개정을 읽지 못했습니다 — {errorMessage(info.error)}
      </div>
    )
  }
  if (!info.data) return null
  const d = info.data

  const start = (c?: RevisionCandidate) => {
    setTask(d.resolved_task ?? d.free_task ?? '')
    setCode(c?.code ?? d.linked?.code ?? '')
    setErr(null)
    setOpen(true)
  }

  return (
    <div className="space-y-2 text-xs">
      <div className="flex items-center gap-2 flex-wrap">
        <GitBranch size={13} className="text-muted" />
        <span className="text-muted">개정</span>
        {d.linked ? (
          <b className="text-fg">{d.linked.key}</b>
        ) : d.resolved_task ? (
          <span className="text-muted">
            과제 <b className="text-fg">{d.resolved_task}</b>
            <span className="ml-1 text-muted">({d.resolved_how === 'alias' ? '별칭' : '코드 일치'})</span>
          </span>
        ) : d.free_task ? (
          // 자유 문자열만 있다 — **붙이지 않았다**고 말한다(붙은 것처럼 보이면 안 된다)
          <span className="text-muted">「{d.free_task}」 — <span className="text-warning">정본 과제에 아직 안 붙었습니다</span></span>
        ) : (
          <span className="text-muted">과제 메타가 없습니다</span>
        )}
        {!open && (
          <Button size="sm" variant="ghost" onClick={() => start()}>
            {d.linked ? '다시 확정' : '확정'}
          </Button>
        )}
        {/* ★확정하는 기능에 되돌리는 길이 없으면 반쪽이다. 개정 **객체는 남는다** —
            그 판에 다른 리포트가 달려 있을 수 있다. */}
        {!open && d.linked && (
          <Button size="sm" variant="ghost" onClick={() => drop.mutate()} disabled={drop.isPending}>
            {drop.isPending ? <Spinner /> : <><Unlink size={13} /> 연결 끊기</>}
          </Button>
        )}
      </div>

      {/* 사람이 끊은 기록 — 자동 잇기 · 수동 메타 고침이 다시 잇지 않는다. 다시 확정하거나 기록을 지우면 풀린다(11-11) */}
      {!d.linked && d.unlinked && (
        <div className="flex items-center gap-2 flex-wrap text-muted">
          <Unlink size={13} />
          <span>
            {d.unlinked.by || '사람'} 이 끊었습니다{d.unlinked.at ? ` (${new Date(d.unlinked.at).toLocaleString()})` : ''} —
            자동 잇기가 다시 잇지 않습니다
          </span>
          <Button size="sm" variant="ghost" onClick={() => clear.mutate()} disabled={clear.isPending}>
            {clear.isPending ? <Spinner /> : '자동 잇기 다시 허용'}
          </Button>
        </div>
      )}

      {/* 폼을 닫은 채 누른 단추가 거절된 까닭 — 폼이 열려 있으면 폼 안에 보인다 */}
      {!open && err && <div className="text-danger whitespace-pre-line">{err}</div>}

      {/* 과제의 허브 처지 — 합쳐짐은 알리고 관리자가 옮긴다(저절로 옮기지 않는다 — 사용자 결정 10-30) */}
      {d.task_state && <TaskStateNotice st={d.task_state} reportId={reportId} />}

      {/* ★어긋남 — 서버가 조용히 맞추지 않은 것을 사람이 보는 자리. 허브가 과제명을 바꿨거나 합쳐서 개정을 옮긴 것은
          잘못이 아니다(수동 메타가 옛 이름일 뿐) — 붉게 그리지 않는다 */}
      {d.mismatch && (d.mismatch.kind === 'renamed' || d.mismatch.kind === 'merged') && (
        <div className="flex items-start gap-2 rounded border border-border bg-bg px-2 py-1.5 text-muted">
          <Info size={13} className="mt-0.5 shrink-0" />
          <span>{d.mismatch.said}</span>
        </div>
      )}
      {d.mismatch && d.mismatch.kind !== 'renamed' && d.mismatch.kind !== 'merged' && (
        <div className="flex items-start gap-2 rounded border border-danger/50 bg-danger/5 px-2 py-1.5">
          <AlertTriangle size={13} className="mt-0.5 shrink-0 text-danger" />
          <div className="space-y-0.5">
            <div className="text-danger">{d.mismatch.said}</div>
            <div className="text-muted">
              이어진 것 <b className="text-fg">{d.mismatch.linked}</b>
              {d.mismatch.eng_meta && <> · 수동 메타 <b className="text-fg">{d.mismatch.eng_meta}</b></>}
            </div>
          </div>
        </div>
      )}

      {/* 후보 — 근거와 함께. 서버가 고르지 않았으므로 화면도 고르지 않는다 */}
      {!!d.candidates.length && (
        <div className="space-y-1">
          <div className="text-muted">개정 후보 — 근거를 보고 고르십시오</div>
          {d.candidates.map((c) => (
            <div key={`${c.source}:${c.code}`} className="flex items-center gap-2 flex-wrap">
              <Badge tone={c.valid ? 'default' : 'canceled'}>{c.code}</Badge>
              <span className="text-muted">{c.evidence}</span>
              {c.valid ? (
                <Button size="sm" variant="ghost" onClick={() => start(c)}>이것으로</Button>
              ) : (
                // ★형식이 아닌 것도 **버리지 않고** 보여 준다 — 사람이 고칠 수 있어야 한다
                <span className="text-warning">쓸 수 없습니다 — {c.why}</span>
              )}
            </div>
          ))}
        </div>
      )}

      {/* 과제 후보 — 자유 문자열이 정본에 안 붙었을 때 */}
      {!!d.task_candidates.length && (
        <div className="space-y-1">
          <div className="text-muted">과제 후보 — 관리자가 별칭을 적으면 다음부터 자동으로 붙습니다(다른 정확 일치가 다른 과제를 가리키면 그때도 후보입니다)</div>
          {d.task_candidates.map((t) => (
            <div key={t.key} className="flex items-center gap-2 flex-wrap">
              <b className="text-fg">{t.key}</b>
              <span className="text-muted">{t.label} — {t.why}</span>
            </div>
          ))}
        </div>
      )}

      {open && (
        <div className="flex items-center gap-2 flex-wrap rounded border border-border px-2 py-1.5">
          <Input value={task} onChange={(e) => setTask(e.target.value)}
                 placeholder="과제명 · 과제코드" className="w-40 text-xs" />
          <Input value={code} onChange={(e) => setCode(e.target.value)}
                 placeholder="dv1 · pv2 · pre · mp" className="w-32 text-xs" />
          <Button size="sm" variant="primary" disabled={!task.trim() || !code.trim() || save.isPending}
                  onClick={() => save.mutate()}>
            {save.isPending ? <Spinner /> : <><Check size={13} /> 확정</>}
          </Button>
          <Button size="sm" variant="ghost" onClick={() => { setOpen(false); setErr(null) }}>취소</Button>
          <span className="text-muted">확정하면 재인제스트에도 지워지지 않습니다</span>
          {err && <span className="text-danger whitespace-pre-line">{err}</span>}
        </div>
      )}

      {/* 이어진 개정의 과제가 먼저다 — 수동 메타가 합쳐지기 전 과제를 말해도 줄은 옮겨진 곳에 있다 */}
      {(d.linked?.task ?? d.resolved_task) && (
        <Chain taskKey={(d.linked?.task ?? d.resolved_task)!} here={reportId} hereSource={d.linked?.source} />
      )}
    </div>
  )
}

/** 과제의 허브 처지 알림. ★합쳐진 과제는 **관리자가 누를 때만** 옮긴다 — 그 과제에 달린 남의 리포트 개정까지 함께 옮기는 일이다. */
function TaskStateNotice({ st, reportId }: { st: TaskState; reportId: string }) {
  const qc = useQueryClient()
  const { user } = useAuth()
  const [err, setErr] = useState<string | null>(null)
  const move = useMutation({
    mutationFn: () => moveMergedTask(st.key),
    onSuccess: () => {
      setErr(null)
      qc.invalidateQueries({ queryKey: ['report-revision', reportId] })
      qc.invalidateQueries({ queryKey: ['task-revisions'] })
      qc.invalidateQueries({ queryKey: ['ontology-merged'] })
    },
    onError: (e) => setErr(errorMessage(e)),
  })
  const box = 'flex items-start gap-2 rounded border px-2 py-1.5'
  if (st.state === 'merged') {
    return (
      <div className={`${box} border-warning/50 bg-warning/5`}>
        <GitMerge size={13} className="mt-0.5 shrink-0 text-warning" />
        <div className="space-y-1">
          <div className="text-warning">
            과제 <b>{st.key}</b> 는 허브에서 <b>{st.into}</b>{st.into_label ? ` (${st.into_label})` : ''} 로 합쳐졌습니다
          </div>
          {!st.into_active ? (
            <div className="text-muted">합쳐진 곳도 허브에 살아 있지 않습니다 — 옮길 곳이 없습니다</div>
          ) : user?.is_system_admin ? (
            <div className="flex items-center gap-2 flex-wrap">
              <Button size="sm" variant="outline" disabled={move.isPending}
                      onClick={() => {
                        if (window.confirm(`${st.key} 에 이어 둔 개정 · 별칭을 모두 ${st.into} 로 옮깁니다. 다른 사람의 리포트도 함께 옮겨집니다.`)) move.mutate()
                      }}>
                {move.isPending ? <Spinner /> : <>{st.into} 로 옮기기</>}
              </Button>
              <span className="text-muted">이 과제의 개정 전부가 옮겨집니다</span>
              {err && <span className="text-danger whitespace-pre-line">{err}</span>}
            </div>
          ) : (
            <div className="text-muted">옮기는 것은 시스템 관리자가 합니다(시스템 상태 → 허브 받기)</div>
          )}
        </div>
      </div>
    )
  }
  const said: Partial<Record<TaskState['state'], string>> = {
    gone: `과제 ${st.key} 는 허브에서 사라졌습니다 — 「사용 안 함」. 이어 둔 개정 · 리포트는 그대로입니다`,
    hidden: `과제 ${st.key} 는 이 자격으로 더 이상 안 보입니다(소유 부서가 옮겨 갔을 수 있습니다) — 이어 둔 것은 그대로입니다`,
    deprecated: `과제 ${st.key} 는 허브가 그만 쓰라고 한 과제입니다 — 새 리포트에는 고르지 마십시오`,
    renamed: `과제 ${st.key} 는 허브에서 ${st.now ?? ''} 로 바뀌었습니다 — 다음 받기가 개정을 옮깁니다`,
    moved: `과제 ${st.key} 는 허브에서 다른 타입(${st.moved_to ?? ''})으로 옮겨졌습니다 — 이어 둔 개정은 그대로입니다. 그쪽의 맞는 과제로 판을 다시 확정하십시오`,
  }
  const text = said[st.state]
  if (!text) return null
  return (
    <div className={`${box} border-border bg-bg text-muted`}>
      <Info size={13} className="mt-0.5 shrink-0" />
      <span>{text}</span>
    </div>
  )
}

/** 같은 과제의 개정 줄 — 어느 판에 결과가 몇 건 달렸는지. 판끼리 견주려면 여기서 고른다.
 *  ★「사람이 확정」 은 **이 리포트의 선**을 누가 이었나(`linked.source`)로 표시한다 — 판의 `rev_source` 는 판 하나에 하나라 여러
 *  리포트가 나눠 쓰고, 남이 자기 리포트를 그 판에 확정했다고 내 리포트까지 사람이 확정한 것처럼 보이면 안 된다(재검토 11-12). */
function Chain({ taskKey, here, hereSource }: { taskKey: string; here: string; hereSource?: string | null }) {
  const line = useQuery({
    queryKey: ['task-revisions', taskKey],
    queryFn: () => compareTaskRevisions(taskKey),
  })
  // 못 읽었으면 「개정 줄 없음」 처럼 숨기지 않는다
  if (line.isError) return <QueryError error={line.error} onRetry={() => line.refetch()} what="같은 과제의 개정 줄을 불러오지 못했습니다" />
  if (line.isLoading || !line.data || line.data.revisions.length === 0) return null
  return (
    <div className="space-y-1">
      <div className="text-muted">
        이 과제의 개정 줄 — 판끼리 견줍니다
        {line.data.scope === 'readable' && <span> · 읽을 수 있는 리포트만 셉니다</span>}
      </div>
      <div className="overflow-x-auto">
        <table className="text-xs">
          <thead className="text-muted">
            <tr>
              <th className="pr-3 text-left">판</th>
              <th className="pr-3 text-right">최악 응력(MPa)</th>
              <th className="pr-3 text-right">앞 판 대비</th>
              <th className="pr-3 text-right">최악 G</th>
              <th className="pr-3 text-left">심각도</th>
              <th className="pr-3 text-right">케이스</th>
              <th className="pr-3 text-right">리포트</th>
            </tr>
          </thead>
          <tbody>
            {line.data.revisions.map((r) => {
              const mine = r.reports.includes(here)
              return (
                <tr key={r.key} className={mine ? 'text-primary' : 'text-muted'}>
                  <td className="pr-3 py-0.5">
                    {r.code}
                    {mine && hereSource === 'manual' && <span className="ml-1" title="이 리포트를 사람이 이 판에 확정했습니다">✓</span>}
                    {mine && <span className="ml-1" title="이 리포트">◂</span>}
                  </td>
                  {/* ★`null` 을 0 으로 그리지 않는다 — 0 은 「쟀는데 0」 으로 읽힌다 */}
                  <td className="pr-3 text-right mono">{r.worst_stress ?? '—'}</td>
                  <td className={`pr-3 text-right mono ${
                    r.d_worst_stress == null ? '' : r.d_worst_stress > 0 ? 'text-danger' : 'text-success'}`}>
                    {r.d_worst_stress == null ? '—'
                      : `${r.d_worst_stress > 0 ? '+' : ''}${r.d_worst_stress}`}
                  </td>
                  <td className="pr-3 text-right mono">{r.worst_g ?? '—'}</td>
                  <td className="pr-3" title={r.max_severity ?? undefined}>{label(SEVERITY_LABEL, r.max_severity)}</td>
                  <td className="pr-3 text-right mono">{r.n_cases || '—'}</td>
                  <td className="pr-3 text-right mono" title={`최악값을 ${r.measured_from}건에서 모았습니다`}>
                    {r.n_reports}
                    {r.measured_from !== r.n_reports && <span className="text-warning"> (읽은 것 {r.measured_from})</span>}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
