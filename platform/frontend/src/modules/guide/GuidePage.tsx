// 길잡이 — 대표 업무 다섯(guide.json · GET /system/guide)을 콘솔 화면의 차례로 보인다. 단계마다 갈 화면 링크, 다음 판 화면은 「준비 중」. 끝에 캠페인 작업대의 차례(콘솔 몫)
import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { KeyRound, PenLine, Target } from 'lucide-react'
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
      <CampaignSteps />
      <Card>
        <CardBody className="flex items-start gap-2 text-xs text-muted">
          <KeyRound size={14} className="shrink-0 mt-0.5" aria-hidden />
          <div>
            같은 업무를 Claude 에서 말로 하려면 <Link to="/tokens" className="text-primary hover:underline">MCP / Claude 연결</Link> 에서 토큰을 받으십시오.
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
                      {writes.has(tool) && <Badge tone="canceled" title="데이터를 바꾸는 단계 — 내용을 확인한 뒤 누르십시오"><PenLine size={10} className="mr-0.5" aria-hidden />바꾸는 단계</Badge>}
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

// 캠페인 작업대 — 여러 런을 묶어 판정하는 차례(guide.json 의 업무 밖 — 콘솔 화면의 길)
const CAMPAIGN_STEPS: Array<{ what: string; where: string; to: string }> = [
  { what: '캠페인 만들기', where: '캠페인 목록의 「새 캠페인」 — 이름 · 과제 · 개발 단계 · 두께 축 · 충격자', to: '/campaigns?new=1' },
  { what: '런 목록 올리기', where: '캠페인 화면 「반입」 탭 — 매니페스트 CSV · JSON(run_key · 각도 · 건강 · 출처)', to: '/campaigns' },
  { what: '런마다 리포트 반입', where: '「반입」 탭의 리포트 반입, 또는 세션 화면 「리포트」 에서 「K 한 번에」 의 캠페인 · 런 열쇠', to: '/campaigns' },
  { what: '건강 · 출처 · 삭제 허가 보기', where: '「건강」 탭 — 문턱 · 런 판정 · 설정 세대 · 필수 추출', to: '/campaigns' },
  { what: '기준값 · 무리 정하기', where: '「설정」 탭 — 일곱 구역을 한 폼에서 한 번에 저장', to: '/campaigns' },
  { what: '각도 분석 · 여유 · 지도', where: '「분석」 탭 — 각도 표 · 통계 · 봉우리 · 여유 · 구면 지도 · 자리 · 핫스팟', to: '/campaigns' },
  { what: '리비전 · 설정 쌍 비교', where: '「비교」 탭 — 파트 짝 표 · 옛/새 설정 세대', to: '/campaigns' },
  { what: '보고서용 묶음', where: '「묶음」 탭 — 판 짓기 · 판 차이', to: '/campaigns' },
  { what: '자동 파이프라인 판정', where: '자동 파이프라인 ③ 판정 캠페인 — 그 캠페인의 기준값으로 통과 · 불합격', to: '/auto' },
]

function CampaignSteps() {
  return (
    <section id="campaign" className="scroll-mt-4">
      <Card>
        <CardHeader>
          <h2 className="font-semibold flex items-center gap-2"><Target size={15} className="text-primary" aria-hidden /> 캠페인 작업대 — 여러 런을 묶어 판정</h2>
          <p className="text-xs text-muted mt-0.5">한 과제 · 한 판의 전각도 · 전위치 런을 캠페인으로 묶어 반입 상태 · 건강 · 각도 분석 · 기준값 여유 · 비교 · 보고서용 묶음까지 봅니다.</p>
        </CardHeader>
        <CardBody>
          <ol className="space-y-2">
            {CAMPAIGN_STEPS.map((s, i) => (
              <li key={s.what} className="flex gap-2.5 text-sm">
                <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-bg text-[11px] text-muted" aria-hidden>{i + 1}</span>
                <div className="min-w-0 flex-1">
                  <div className="font-medium">{s.what}</div>
                  <div className="text-xs text-muted">{s.where} <Link to={s.to} className="text-primary hover:underline whitespace-nowrap">열기 →</Link></div>
                </div>
              </li>
            ))}
          </ol>
        </CardBody>
      </Card>
    </section>
  )
}
