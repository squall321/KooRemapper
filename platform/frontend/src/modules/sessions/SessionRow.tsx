// 목록의 세션 한 줄 — 작은 그림 · 이름 · 덱 요지(파트 · 질량 · 크기) · 볼 것 하나 · 작업과 리포트 수. 세션 목록과 대시보드가 함께 쓴다
import { Link } from 'react-router-dom'
import { AlertTriangle, CircleX, GitFork, Users } from 'lucide-react'
import type { SessionSummary } from '@/shared/api/types'
import { Badge, Spinner } from '@/shared/ui/ui'
import { DeckThumb } from '@/shared/components/DeckThumb'
import { cn, fmtDate } from '@/shared/lib/cn'
import { fmtAgo, fmtCount, fmtMass, fmtSize } from '@/shared/lib/quantity'
import { VIS_LABEL } from './sharing'

/** 덱의 한 줄 — 잰 칸만 적는다. 덱이 없으면 파일 수로 */
function facts(s: SessionSummary): string {
  const b = s.brief
  const out = b ? [b.parts != null && `파트 ${fmtCount(b.parts)}개`, b.mass_g != null && fmtMass(b.mass_g) + (b.bulk ? '(바닥판 따위 빼고)' : ''), b.size_mm && fmtSize(b.size_mm)] : []
  return out.filter(Boolean).join(' · ') || (s.file_count ? `파일 ${fmtCount(s.file_count)}개` : '아직 올린 파일이 없습니다')
}

function lineage(s: SessionSummary): string | null {
  const d = s.derived_from
  if (!d) return null
  return d.kind === 'app' ? [d.app, d.item, d.revision].filter(Boolean).join(' · ') + ' 에서 돌아옴' : d.kind === 'variant' ? '일괄 후보에서 고른 덱' : d.kind === 'setdeck' ? '자리마다 상세를 켠 덱' : '개정으로 이월한 덱'
}

export function SessionRow({ s }: { s: SessionSummary }) {
  const b = s.brief, a = s.activity, from = lineage(s)
  const bad = !!b?.errors
  return (
    // 폭은 화면이 아니라 이 줄이 놓인 자리로 잰다 — 대시보드의 좁은 칸에서는 오른쪽 칸을 아래로 내린다
    <Link to={`/sessions/${s.id}`} className="block hover:bg-soft [container-type:inline-size]">
    <span className="grid grid-cols-[84px_minmax(0,1fr)] items-center gap-x-4 gap-y-1 px-3 py-3 sm:grid-cols-[108px_minmax(0,1fr)] sm:px-4 [@container_(min-width:640px)]:grid-cols-[108px_minmax(0,1fr)_auto]">
      <DeckThumb sessionId={s.id} fileId={b?.file_id ?? s.main_deck?.file_id} className="h-14 w-[84px] sm:h-[72px] sm:w-[108px]" />
      <span className="min-w-0">
        <span className="flex items-center gap-2">
          <span className="truncate text-[15px] font-semibold">{s.name}</span>
          {s.mine === false
            ? <Badge tone="running" className="shrink-0"><Users size={11} className="mr-1" aria-hidden />공유받음</Badge>
            : s.visibility && s.visibility !== 'private' && <Badge className="shrink-0" title="공개 범위">{VIS_LABEL[s.visibility]}</Badge>}
        </span>
        <span className="mt-0.5 block truncate text-[13px] text-muted">{facts(s)}</span>
        {b?.top
          ? <span className={cn('mt-0.5 flex items-center gap-1.5 text-[13px]', bad ? 'text-danger' : 'text-fg')}>
              {bad ? <CircleX size={13} className="shrink-0" aria-label="오류" /> : <AlertTriangle size={13} className="shrink-0 text-warning" aria-label="경고" />}
              <span className="truncate">{b.top}</span>
            </span>
          : s.description && <span className="mt-0.5 block truncate text-[13px] text-muted">{s.description}</span>}
      </span>
      <span className="col-start-2 flex min-w-0 flex-wrap items-center gap-x-3 text-xs text-muted [@container_(min-width:640px)]:col-start-3 [@container_(min-width:640px)]:flex-col [@container_(min-width:640px)]:items-end [@container_(min-width:640px)]:gap-1">
        {a && (a.running > 0
          ? <span className="inline-flex items-center gap-1.5 font-medium text-primary"><Spinner className="h-3 w-3" /> 작업 {fmtCount(a.running)}개 도는 중</span>
          : (a.jobs > 0 || a.reports > 0) && <span>{[a.jobs > 0 && `작업 ${fmtCount(a.jobs)}`, a.reports > 0 && `리포트 ${fmtCount(a.reports)}`].filter(Boolean).join(' · ')}</span>)}
        {from && <span className="flex min-w-0 max-w-[min(16rem,100%)] items-center gap-1" title={from}><GitFork size={12} className="shrink-0" aria-hidden /><span className="truncate">{from}</span></span>}
        {s.mine === false && s.owner && <span className="max-w-[12rem] truncate">{s.owner.display_name || s.owner.email}</span>}
        {s.task_key && <span className="max-w-[12rem] truncate" title="허브 과제 · 개발 단계">{s.task_key}{s.dev_rev ? ` · ${s.dev_rev}` : ''}</span>}
        <span title={fmtDate(s.updated_at)}>{fmtAgo(s.updated_at)}</span>
      </span>
    </span>
    </Link>
  )
}
