// 같은 그룹 공유 화면 조각 — 공개 범위 고르기 · 남의 세션 파일을 내 세션으로 가져오기
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CopyPlus } from 'lucide-react'
import { importSessionFiles, listSessions, updateSession } from '@/shared/api/endpoints'
import { errorMessage } from '@/shared/api/client'
import { useAuth } from '@/shared/auth/AuthContext'
import type { SessionSummary, SessionVisibility } from '@/shared/api/types'
import { Button, Select, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'

export const VIS_LABEL: Record<SessionVisibility, string> = {
  private: '비공개', department: '같은 그룹', team: '같은 팀', company: '전사',
}

// 고르는 칸은 셋 — 팀(team)은 받는 소속이 없어 늘 아무에게도 안 보이므로 지금 값일 때만 보인다.
export function VisibilityControl({ session }: { session: SessionSummary }) {
  const qc = useQueryClient()
  const { user } = useAuth()
  const [err, setErr] = useState<string | null>(null)
  const cur = session.visibility ?? 'private'
  const save = useMutation({
    mutationFn: (v: SessionVisibility) => updateSession(session.id, { visibility: v }),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['session', session.id] }); qc.invalidateQueries({ queryKey: ['sessions'] }) },
    onError: (e) => setErr(errorMessage(e)),
  })
  const levels: SessionVisibility[] = cur === 'team' ? ['private', 'team', 'department', 'company'] : ['private', 'department', 'company']
  const noGroup = (cur === 'department' || cur === 'team') && !user?.department
  return (
    <div className="flex flex-col items-end gap-1 text-xs">
      <label className="flex items-center gap-2 text-muted">
        공개 범위
        {/* 공용 Select 는 w-full 이라 폭은 상자로 준다 */}
        <div className="w-28 shrink-0">
          <Select value={cur} disabled={save.isPending} onChange={(e) => save.mutate(e.target.value as SessionVisibility)} className="text-xs">
            {levels.map((v) => <option key={v} value={v}>{VIS_LABEL[v]}</option>)}
          </Select>
        </div>
      </label>
      {cur === 'department' && user?.department && <span className="text-muted">그룹 「{user.department}」 사람이 보고 가져갈 수 있다</span>}
      {noGroup && <span className="text-warning">내 그룹이 비어 있어 아무에게도 안 보인다 — 포털로 들어오거나 관리자에게 그룹을 받으라</span>}
      {err && <span className="text-danger whitespace-pre-line">{err}</span>}
    </div>
  )
}

// 남의 세션 파일을 내 세션으로 — 대상은 내 세션만 고른다. 한 번에 50개까지, 하나라도 못 가져오면 아무것도 안 가져온다.
export function ImportPicker({ fromSessionId, fileIds, label }: { fromSessionId: string; fileIds: number[]; label: string }) {
  const qc = useQueryClient()
  const sessions = useQuery({ queryKey: ['sessions'], queryFn: () => listSessions() })
  const mine = (sessions.data?.items ?? []).filter((s) => s.mine !== false && s.id !== fromSessionId)
  const [target, setTarget] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [done, setDone] = useState<{ id: string; name: string; n: number } | null>(null)
  const run = useMutation({
    mutationFn: () => importSessionFiles(target, fromSessionId, fileIds),
    onSuccess: (rows) => {
      setErr(null)
      setDone({ id: target, name: mine.find((s) => s.id === target)?.name ?? target, n: rows.length })
      qc.invalidateQueries({ queryKey: ['session', target] })
      qc.invalidateQueries({ queryKey: ['sessions'] })
    },
    onError: (e) => setErr(errorMessage(e)),
  })
  if (sessions.isLoading) return <Spinner />
  if (sessions.isError) return <QueryError error={sessions.error} onRetry={() => sessions.refetch()} what="내 세션 목록을 불러오지 못했습니다" />
  if (!mine.length) return <div className="text-xs text-muted">가져갈 내 세션이 없다 — <Link to="/sessions" className="text-primary">세션 목록</Link>에서 먼저 만들라.</div>
  return (
    <div className="space-y-1 text-xs">
      <div className="flex items-center gap-2 flex-wrap">
        <div className="w-56 shrink-0">
          <Select value={target} onChange={(e) => { setTarget(e.target.value); setDone(null) }} className="text-xs">
            <option value="">가져갈 내 세션…</option>
            {mine.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </Select>
        </div>
        <Button size="sm" variant="primary" disabled={!target || run.isPending} onClick={() => run.mutate()}>
          {run.isPending ? <Spinner /> : <CopyPlus size={13} />} {label}
        </Button>
      </div>
      {sessions.data?.truncated && (
        <div className="text-muted">
          세션 {sessions.data.items.length} / 전체 {sessions.data.total} 가운데서 고른다 — 최근 수정한 세션만 보인다
        </div>
      )}
      {done && <div className="text-success">{done.n}개를 <Link to={`/sessions/${done.id}`} className="underline">{done.name}</Link> 로 가져왔다.</div>}
      {err && <div className="text-danger whitespace-pre-wrap">{err}</div>}
    </div>
  )
}
