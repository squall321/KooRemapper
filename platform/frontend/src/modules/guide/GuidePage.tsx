// 길잡이 — 대표 업무 다섯(guide.json · GET /system/guide)을 콘솔 화면의 차례로 보인다. 단계마다 갈 화면 링크, 다음 판 화면은 「준비 중」
import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { KeyRound, PenLine } from 'lucide-react'
import { Badge, Card, CardBody, CardHeader, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { getGuide, type GuideWorkflow } from './api'
import { CONSOLE_NOTE, STEP_MAP } from './steps'
import { GettingStarted } from './GettingStarted'

export function GuidePage() {
  const guide = useQuery({ queryKey: ['guide'], queryFn: getGuide, staleTime: 600_000 })
  const { hash } = useLocation()
  // #업무 로 들어오면 그 업무로 내려간다(대시보드의 업무 링크)
  useEffect(() => {
    if (!hash || !guide.data) return
    document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ block: 'start' })
  }, [hash, guide.data])

  return (
    <div className="space-y-4">
      <PageHeader title="길잡이" desc="DynaForge 로 하는 대표 업무를 콘솔 화면의 차례로 안내합니다. 단계의 링크를 누르면 그 화면으로 갑니다." />
      <GettingStarted />
      {guide.isLoading ? <div className="p-6 text-center"><Spinner /></div>
        : guide.isError ? <QueryError error={guide.error} onRetry={() => guide.refetch()} what="대표 업무 표를 불러오지 못했습니다" />
        : (
          <>
            <nav aria-label="업무 바로 가기" className="flex flex-wrap gap-2 text-xs">
              {guide.data!.workflows.map((w) => (
                <a key={w.key} href={`#${w.key}`} className="rounded-full border border-border px-2.5 py-1 hover:border-primary hover:text-primary">{w.title}</a>
              ))}
            </nav>
            {guide.data!.workflows.map((w, i) => <Workflow key={w.key} w={w} n={i + 1} />)}
          </>
        )}
      <Card>
        <CardBody className="flex items-start gap-2 text-xs text-muted">
          <KeyRound size={14} className="shrink-0 mt-0.5" aria-hidden />
          <div>
            같은 업무를 Claude 에서 말로 하려면 <Link to="/tokens" className="text-primary hover:underline">MCP / Claude 연결</Link> 에서 토큰을 받습니다.
            단계 옆의 작은 글씨가 그 단계의 MCP 도구 이름입니다. 콘솔만 쓴다면 필요 없습니다.
          </div>
        </CardBody>
      </Card>
    </div>
  )
}

function Workflow({ w, n }: { w: GuideWorkflow; n: number }) {
  const writes = new Set(w.writes)
  const note = CONSOLE_NOTE[w.key]
  return (
    <section id={w.key} className="scroll-mt-4">
      <Card>
        <CardHeader>
          <h2 className="font-semibold">{n}. {w.title}</h2>
          <p className="text-xs text-muted mt-0.5">{w.purpose}</p>
        </CardHeader>
        <CardBody className="space-y-3">
          <ol className="space-y-2">
            {w.steps.map((tool, i) => {
              const st = STEP_MAP[tool]
              return (
                <li key={tool + i} className="flex gap-2.5 text-sm">
                  <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-bg text-[11px] text-muted" aria-hidden>{i + 1}</span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <span className="font-medium">{st?.what ?? tool}</span>
                      {writes.has(tool) && <Badge tone="canceled" title="데이터를 바꾸는 단계 — 내용을 확인한 뒤 누릅니다"><PenLine size={10} className="mr-0.5" aria-hidden />바꾸는 단계</Badge>}
                      {st?.pending && <Badge title={st.pending}>준비 중</Badge>}
                      <code className="text-[10px] text-muted/80" title="MCP 도구 이름">{tool}</code>
                    </div>
                    {st ? (
                      <div className="text-xs text-muted">
                        {st.where}{st.pending ? ` — ${st.pending}` : ''}{' '}
                        <Link to={st.to} className="text-primary hover:underline whitespace-nowrap">열기 →</Link>
                      </div>
                    ) : (
                      <div className="text-xs text-warning">이 단계는 아직 콘솔 화면에 잇지 않았습니다(MCP 도구 {tool}).</div>
                    )}
                  </div>
                </li>
              )
            })}
          </ol>
          {/* 차례에는 없지만 필요할 때 하는 쓰기(예: 새 리포트 들이기) */}
          {w.writes.filter((t) => !w.steps.includes(t)).map((tool) => {
            const st = STEP_MAP[tool]
            return (
              <div key={tool} className="text-xs text-muted border-t border-border pt-2">
                <span className="font-medium text-fg">필요할 때 — {st?.what ?? tool}</span> <code className="text-[10px] text-muted/80">{tool}</code>
                {st && <> · {st.where} <Link to={st.to} className="text-primary hover:underline whitespace-nowrap">열기 →</Link></>}
              </div>
            )
          })}
          {note && <p className="text-xs text-muted border-t border-border pt-2">💡 {note}</p>}
        </CardBody>
      </Card>
    </section>
  )
}
