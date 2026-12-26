// 대시보드의 첫 칸 「지금 볼 것」 — 서버가 급한 차례로 모은 할 일(실패로 남은 작업 · 오류 있는 덱 · 돌아온 덱 · 위험 소견)과 도는 작업
import { Link } from 'react-router-dom'
import { ArrowRight, AlertTriangle, CheckCircle2, CircleX, Inbox } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { Attention, AttentionItem } from '@/shared/api/types'
import { Card, CardBody, CardHeader, Spinner } from '@/shared/ui/ui'
import { fmtDate } from '@/shared/lib/cn'
import { fmtAgo } from '@/shared/lib/quantity'

const LEVEL: Record<AttentionItem['level'], [LucideIcon, string, string]> = {
  error: [CircleX, 'text-danger', '고칠 것'], warn: [AlertTriangle, 'text-warning', '살필 것'], info: [Inbox, 'text-primary', '새로 온 것'],
}

export function AttentionPanel({ data }: { data: Attention }) {
  const { items, running, total } = data
  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 className="text-base font-semibold">지금 볼 것</h2>
        {total > 0 && <span className="text-sm text-muted">{total}건</span>}
        {running.length > 0 && (
          <span className="ml-auto flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-[13px]" aria-label="도는 작업">
            <Spinner className="h-3.5 w-3.5 text-primary" />
            {running.slice(0, 3).map((j) => (
              <Link key={j.id} to={`/jobs/${j.id}`} className="hover:text-primary hover:underline" title={j.session_name}>
                <span className="mono">{j.operation}</span>{j.progress != null ? ` ${j.progress}%` : j.status === 'queued' ? ' 대기' : ''}
              </Link>
            ))}
            {running.length > 3 && <Link to="/jobs?status=active" className="text-primary hover:underline">외 {running.length - 3}개</Link>}
          </span>
        )}
      </CardHeader>
      {items.length ? (
        <ul className="divide-y divide-border">
          {items.map((i, k) => {
            const [Icon, tone, name] = LEVEL[i.level]
            return (
              <li key={k}>
                <Link to={i.href} className="group flex items-start gap-3 px-4 py-3 hover:bg-soft">
                  <Icon size={18} className={`mt-0.5 shrink-0 ${tone}`} aria-label={name} />
                  <span className="min-w-0 flex-1">
                    <span className="block break-words text-sm font-medium group-hover:text-primary">{i.title}</span>
                    {i.detail && <span className="mt-0.5 line-clamp-2 break-words text-[13px] text-muted">{i.detail}</span>}
                    <span className="mt-0.5 block truncate text-xs text-muted">{i.session_name} · <span title={fmtDate(i.at)}>{fmtAgo(i.at)}</span></span>
                  </span>
                  <ArrowRight size={16} className="mt-0.5 shrink-0 text-muted group-hover:text-primary" aria-hidden />
                </Link>
              </li>
            )
          })}
        </ul>
      ) : (
        <CardBody className="flex items-center gap-2.5 text-sm">
          <CheckCircle2 size={18} className="shrink-0 text-success" aria-hidden />
          <span>지금 손댈 것이 없습니다. <span className="text-muted">실패로 남은 작업, 오류가 있는 덱, 부품 앱이 돌려준 덱, 위험 소견이 있는 리포트가 생기면 여기에 나옵니다.</span></span>
        </CardBody>
      )}
      {(total > items.length || data.capped) && (
        <div className="border-t border-border px-4 py-2 text-xs text-muted">
          {total > items.length && `급한 ${items.length}건만 보였습니다. `}{data.capped && `덱은 최근에 고친 세션 ${data.sessions.looked}개까지만 살폈습니다.`}
        </div>
      )}
    </Card>
  )
}
