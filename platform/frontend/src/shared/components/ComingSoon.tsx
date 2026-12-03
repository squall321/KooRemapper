// 아직 화면이 없는 메뉴 자리 — 빈 화면 대신 「준비 중」 과 무엇이 들어올지 · 지금 갈 곳을 보인다
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Hourglass } from 'lucide-react'
import { Card, CardBody } from '@/shared/ui/ui'
import { PageHeader } from './PageHeader'

export function ComingSoon({ title, what, now }: {
  title: string
  /** 이 자리에 들어올 화면 — 한두 문장 */
  what: ReactNode
  /** 지금 대신 갈 수 있는 곳(없으면 생략) */
  now?: { to: string; label: string }[]
}) {
  return (
    <div>
      <PageHeader title={title} />
      <Card>
        <CardBody className="flex gap-3 py-8">
          <Hourglass size={22} className="text-primary shrink-0 mt-0.5" aria-hidden />
          <div className="space-y-2 text-sm">
            <div className="font-medium">준비 중입니다</div>
            <div className="text-muted">{what}</div>
            {now && now.length > 0 && (
              <div className="flex flex-wrap gap-x-4 gap-y-1 pt-1">
                {now.map((n) => (
                  <Link key={n.to} to={n.to} className="text-primary hover:underline">{n.label} →</Link>
                ))}
              </div>
            )}
          </div>
        </CardBody>
      </Card>
    </div>
  )
}
