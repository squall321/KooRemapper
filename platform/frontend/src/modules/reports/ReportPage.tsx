// 리포트 하나의 화면 — 본문(ReportBody)을 넓게 그리고 보는 자리를 주소에 둔다(?view= 갈래 · ?tab= 분석 갈래 안의 갈래 · ?part= 지도에서 볼 파트)
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { ArrowLeft } from 'lucide-react'
import { getReport, getSession } from '@/shared/api/endpoints'
import { Badge, EmptyState, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { REPORT_KIND_LABEL, label } from '@/shared/lib/labels'
import { fmtDate } from '@/shared/lib/cn'
import { ReportBody, type ReportNav } from '@/modules/sessions/ReportsPanel'

export function ReportPage() {
  const { id = '' } = useParams()
  const [sp, setSp] = useSearchParams()
  const report = useQuery({ queryKey: ['report', id], queryFn: () => getReport(id) })
  const r = report.data
  // 세션 — 파일 이름(원본 K파일 고르기)과 주인인가(고치기 칸). 세션은 못 봐도 리포트는 읽을 수 있다(같은 소속) — 그때는 읽기만.
  const session = useQuery({ queryKey: ['session', r?.session_id], queryFn: () => getSession(r!.session_id), enabled: !!r?.session_id, retry: false })

  if (report.isLoading) return <div className="p-10 text-center"><Spinner /></div>
  if (report.isError || !r) {
    const notFound = axios.isAxiosError(report.error) && report.error.response?.status === 404
    return (
      <div className="space-y-3">
        <Link to="/sessions" className="text-xs text-muted flex items-center gap-1"><ArrowLeft size={12} aria-hidden /> 세션 목록</Link>
        {notFound
          ? <EmptyState title="리포트를 찾을 수 없습니다" hint="지워졌거나 볼 수 있는 범위 밖의 리포트입니다." />
          : <QueryError error={report.error} onRetry={() => report.refetch()} what="리포트를 불러오지 못했습니다" />}
      </div>
    )
  }
  const readOnly = !session.data || session.data.mine === false
  const part = Number(sp.get('part'))
  const nav: ReportNav = { view: sp.get('view'), tab: sp.get('tab'), part: sp.has('part') && Number.isInteger(part) ? part : null }
  // 분석 갈래는 ?tab= 만으로 열리므로(예전부터의 링크) view 를 함께 적지 않는다. 개요는 아무것도 없는 주소다
  const go = (n: ReportNav) => {
    const q = new URLSearchParams(sp)
    const put = (k: string, v: string | null) => (v ? q.set(k, v) : q.delete(k))
    put('tab', n.tab ?? null)
    put('view', n.tab || n.view === 'overview' ? null : n.view ?? null)
    put('part', n.part != null ? String(n.part) : null)
    setSp(q, { replace: true })
  }
  const title = r.label ?? r.project_name ?? r.id
  return (
    <div className="space-y-3">
      <Link to={`/sessions/${r.session_id}`} className="text-xs text-muted flex items-center gap-1">
        <ArrowLeft size={12} aria-hidden /> {session.data?.name ?? '세션'}
      </Link>
      <PageHeader
        title={title}
        desc={<span className="inline-flex flex-wrap items-center gap-2">
          <Badge tone="running" title={r.kind}>{label(REPORT_KIND_LABEL, r.kind)}</Badge>
          <span>반입 {fmtDate(r.created_at)}</span>
          {readOnly && <span className="text-muted">· 읽기 전용(내 세션이 아님)</span>}
        </span>}
      />
      {session.isLoading ? <Spinner /> : (
          <PanelBoundary name="리포트" resetKey={r.id}>
            {/* 리포트마다 본문을 새로 붙인다(key) — 캐시에 든 같은 세션의 다른 리포트로 옮기면 본문이 떨어지지 않아 앞 리포트의 원본 틀 · 주소
                상태가 남았다(콘솔 검토 11차 D4 · 사용자 결정 12-14 「ReportPage 에서 리포트마다 본문 부품을 새로 붙이게(`key={r.id}`) 하고, 재현
                탐침을 e2e 로 옮긴다.」) */}
            <ReportBody key={r.id} sessionId={r.session_id} reportId={r.id} files={session.data?.files ?? []} readOnly={readOnly} nav={nav} onNav={go} />
          </PanelBoundary>
      )}
    </div>
  )
}
