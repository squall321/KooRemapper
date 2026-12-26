// 코퍼스 통계 /corpus — 조직 전체의 모델 규모 · 물성 카드 · 요소 정식 · 접촉 · 오퍼레이션 · 리포트 분포를 한 화면에(개인 식별 없음 · 목록 상한은 주소에)
import type { ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import type { UseQueryResult } from '@tanstack/react-query'
import { Card, CardBody, CardHeader, EmptyState, Select, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { SeverityBadge } from '@/shared/components/Labels'
import { REPORT_KIND_LABEL, label } from '@/shared/lib/labels'
import { opLabel } from '@/shared/lib/operations'
import {
  CORPUS_LIMITS, corpusSummary, materialUsage, operationUsage, reportCorpus, sectionContactUsage, type Dist,
} from './api'

const fmt = (n: number | undefined) => (n == null ? '—' : n.toLocaleString('ko-KR'))

/** 불러오기 · 실패 · 그리기를 한 자리에서 — 카드 하나가 깨져도 다른 카드는 남는다 */
function Block<T>({ title, q, right, children }: { title: string; q: UseQueryResult<T>; right?: ReactNode; children: (d: T) => ReactNode }) {
  return (
    <Card>
      <CardHeader className="flex items-center justify-between gap-2 flex-wrap">
        <h2 className="text-sm font-medium">{title}</h2>
        {right}
      </CardHeader>
      <CardBody>
        {q.isLoading ? <Spinner />
          : q.isError || !q.data ? <QueryError error={q.error} onRetry={() => q.refetch()} what={`${title} — 불러오지 못했습니다`} />
          : children(q.data)}
      </CardBody>
    </Card>
  )
}

function LimitSelect({ value, onChange, what }: { value: number; onChange: (n: number) => void; what: string }) {
  return (
    <label className="text-xs text-muted inline-flex items-center gap-1.5">{what}
      <Select className="h-8 w-20 text-xs" value={value} onChange={(e) => onChange(Number(e.target.value))}>
        {CORPUS_LIMITS.map((n) => <option key={n} value={n}>상위 {n}</option>)}
      </Select>
    </label>
  )
}

/** 상위 N 개만 오는 목록이 꽉 찼으면 더 있을 수 있다고 말한다(서버가 전체 종류 수를 주지 않는다) */
function FullNote({ n, limit }: { n: number; limit: number }) {
  return n >= limit ? <p className="mt-2 text-xs text-warning">상위 {limit}개로 꽉 찼습니다 — 더 있을 수 있습니다(상한을 올려 보십시오).</p> : null
}

export function CorpusPage() {
  const [sp, setSp] = useSearchParams()
  const lim = (k: string, d: number) => { const n = Number(sp.get(k)); return (CORPUS_LIMITS as readonly number[]).includes(n) ? n : d }
  const mLimit = lim('materials', 30)
  const sLimit = lim('cards', 20)
  const setLim = (k: string, n: number, d: number) => {
    const next = new URLSearchParams(sp)
    if (n === d) next.delete(k)
    else next.set(k, String(n))
    setSp(next, { replace: true })
  }
  const summary = useQuery({ queryKey: ['corpus', 'summary'], queryFn: corpusSummary, staleTime: 60_000 })
  const materials = useQuery({ queryKey: ['corpus', 'materials', mLimit], queryFn: () => materialUsage(mLimit), staleTime: 60_000 })
  const cards = useQuery({ queryKey: ['corpus', 'cards', sLimit], queryFn: () => sectionContactUsage(sLimit), staleTime: 60_000 })
  const ops = useQuery({ queryKey: ['corpus', 'operations'], queryFn: operationUsage, staleTime: 60_000 })
  const reports = useQuery({ queryKey: ['corpus', 'reports'], queryFn: reportCorpus, staleTime: 60_000 })

  return (
    <div>
      <PageHeader title="코퍼스 통계"
                  desc="조직 전체가 다뤄 온 모델 · 실행 · 리포트의 분포입니다 — 「우리 조직은 이렇게」 를 근거로 말할 때 씁니다. 모든 사용자의 것을 세지만 소유자 · 세션 이름 · 파일 이름은 담지 않습니다. 내 것은 세션 · 리포트 화면에서 보십시오." />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <PanelBoundary name="모델 규모">
          <Block title="모델 규모" q={summary}>{(d) => (
            <div className="space-y-3">
              <dl className="grid grid-cols-3 gap-2 text-center">
                {([['세션', d.sessions], ['파일', d.files], ['작업', d.jobs]] as const).map(([k, v]) => (
                  <div key={k} className="rounded border border-border p-2"><dt className="text-xs text-muted">{k}</dt><dd className="text-lg font-semibold tabular-nums">{fmt(v)}</dd></div>
                ))}
              </dl>
              <table className="w-full text-xs">
                <caption className="text-left text-muted pb-1">메시 규모 — 올릴 때 잰 메타에 값이 있는 파일만 셉니다(n 이 작으면 분포를 조심해 읽으십시오)</caption>
                <thead className="text-muted"><tr className="border-b border-border text-left"><th className="py-1">항목</th><th className="whitespace-nowrap pl-3 text-right">n</th><th className="whitespace-nowrap pl-3 text-right">최소</th><th className="whitespace-nowrap pl-3 text-right">가운데</th><th className="whitespace-nowrap pl-3 text-right">최대</th><th className="whitespace-nowrap pl-3 text-right">합</th></tr></thead>
                <tbody>
                  {([['절점', d.mesh_scale.nodes], ['요소', d.mesh_scale.elements], ['파트', d.mesh_scale.parts]] as [string, Dist][]).map(([k, v]) => (
                    <tr key={k} className="border-b border-border/50"><td className="py-1">{k}</td><td className="text-right tabular-nums">{fmt(v.n)}</td><td className="text-right tabular-nums">{fmt(v.min)}</td>
                      <td className="text-right tabular-nums">{fmt(v.median)}</td><td className="text-right tabular-nums">{fmt(v.max)}</td><td className="text-right tabular-nums">{fmt(v.total)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}</Block>
        </PanelBoundary>

        <PanelBoundary name="리포트 분포">
          <Block title="리포트 분포" q={reports}>{(d) => (
            !d.reports ? <EmptyState title="반입된 리포트가 아직 없습니다" hint="0 은 셌는데 없다는 뜻입니다 — 못 셌으면 오류가 납니다." /> : (
              <div className="space-y-3 text-xs">
                <div className="flex flex-wrap gap-x-4 gap-y-1"><span>리포트 <b className="tabular-nums">{fmt(d.reports)}</b></span><span>케이스 <b className="tabular-nums">{fmt(d.cases)}</b></span>
                  {d.by_kind.map((k) => <span key={k.kind}>{label(REPORT_KIND_LABEL, k.kind)} <b className="tabular-nums">{fmt(k.reports)}</b></span>)}</div>
                <div className="flex flex-wrap items-center gap-2">소견 심각도
                  {Object.entries(d.findings_by_severity).map(([s, n]) => <span key={s} className="inline-flex items-center gap-1"><SeverityBadge severity={s} /><b className="tabular-nums">{fmt(n)}</b></span>)}</div>
                <table className="w-full">
                  <caption className="text-left text-muted pb-1">되풀이되는 소견 — 여러 리포트에 나온 것부터 열 가지. 설계 규칙으로 삼을 후보입니다</caption>
                  <thead className="text-muted"><tr className="border-b border-border text-left"><th className="py-1">소견</th><th className="whitespace-nowrap pl-3 text-right">리포트</th><th className="whitespace-nowrap pl-3 text-right">소견 수</th></tr></thead>
                  <tbody>{d.frequent_findings.map((f) => (
                    <tr key={f.title} className="border-b border-border/50"><td className="py-1"><span className="flex items-center gap-1.5"><SeverityBadge severity={f.severity} />{f.title}</span></td>
                      <td className="text-right tabular-nums">{fmt(f.reports)}</td><td className="text-right tabular-nums">{fmt(f.count)}</td></tr>))}</tbody>
                </table>
              </div>
            )
          )}</Block>
        </PanelBoundary>

        <PanelBoundary name="물성 카드">
          <Block title="물성 카드" q={materials} right={<LimitSelect what="목록" value={mLimit} onChange={(n) => setLim('materials', n, 30)} />}>{(d) => (
            <div className="text-xs">
              <p className="text-muted mb-2">메타가 있는 파일 {fmt(d.n_files_scanned)}개 가운데 물성 카드가 있는 파일 {fmt(d.n_files_with_material)}개 — 파일 수가 많은 차례입니다.</p>
              {!d.materials.length ? <EmptyState title="센 물성 카드가 없습니다" /> : (
                <table className="w-full">
                  <thead className="text-muted"><tr className="border-b border-border text-left"><th className="py-1">카드</th><th className="whitespace-nowrap pl-3 text-right">파일</th><th className="whitespace-nowrap pl-3 text-right">카드 수</th></tr></thead>
                  <tbody>{d.materials.map((m) => <tr key={m.card} className="border-b border-border/50"><td className="break-all py-1 mono">{m.card}</td><td className="text-right tabular-nums">{fmt(m.files)}</td><td className="text-right tabular-nums">{fmt(m.occurrences)}</td></tr>)}</tbody>
                </table>
              )}
              <FullNote n={d.materials.length} limit={mLimit} />
            </div>
          )}</Block>
        </PanelBoundary>

        <PanelBoundary name="요소 정식 · 접촉 카드">
          <Block title="요소 정식 · 접촉 카드" q={cards} right={<LimitSelect what="목록마다" value={sLimit} onChange={(n) => setLim('cards', n, 20)} />}>{(d) => (
            <div className="text-xs space-y-3">
              <p className="text-muted">메타가 있는 파일 {fmt(d.n_files_scanned)}개에서 그 카드가 나온 파일 수입니다.</p>
              {([['요소 정식(*SECTION_…)', d.sections], ['접촉(*CONTACT_…)', d.contacts]] as const).map(([t, rows]) => (
                <div key={t}>
                  <table className="w-full">
                    <caption className="text-left text-muted pb-1">{t}</caption>
                    <tbody>{rows.map((r) => <tr key={r.card} className="border-b border-border/50"><td className="break-all py-1 mono">{r.card}</td><td className="text-right tabular-nums">{fmt(r.files)}</td></tr>)}</tbody>
                  </table>
                  {!rows.length && <div className="text-muted">센 카드가 없습니다.</div>}
                  <FullNote n={rows.length} limit={sLimit} />
                </div>
              ))}
            </div>
          )}</Block>
        </PanelBoundary>

        <div className="lg:col-span-2">
          <PanelBoundary name="오퍼레이션 실행">
            <Block title="오퍼레이션 실행" q={ops}>{(d) => (
              <div className="text-xs overflow-x-auto">
                <p className="text-muted mb-2">작업 {fmt(d.n_jobs)}건 — 실행 이력 기준이라 한 번도 안 돌린 오퍼레이션은 없습니다. 실패에는 취소가 들고, 그 밖은 아직 끝나지 않은 작업 등입니다.</p>
                {!d.operations.length ? <EmptyState title="실행 이력이 없습니다" /> : (
                  <table className="w-full">
                    <thead className="text-muted"><tr className="border-b border-border text-left"><th className="py-1">오퍼레이션</th><th className="whitespace-nowrap pl-3 text-right">전체</th><th className="whitespace-nowrap pl-3 text-right">성공</th><th className="whitespace-nowrap pl-3 text-right">실패</th><th className="whitespace-nowrap pl-3 text-right">그 밖</th><th className="whitespace-nowrap pl-3 text-right">성공률</th></tr></thead>
                    <tbody>{d.operations.map((o) => {
                      const ended = o.succeeded + o.failed
                      return (
                        <tr key={o.operation} className="border-b border-border/50">
                          <td className="py-1">{opLabel(o.operation)}{opLabel(o.operation) !== o.operation && <span className="ml-1.5 mono text-muted">{o.operation}</span>}</td>
                          <td className="text-right tabular-nums">{fmt(o.total)}</td><td className="text-right tabular-nums text-success">{fmt(o.succeeded)}</td>
                          <td className="text-right tabular-nums text-danger">{fmt(o.failed)}</td><td className="text-right tabular-nums">{fmt(o.other)}</td>
                          <td className="text-right tabular-nums">{ended ? `${Math.round((o.succeeded / ended) * 100)}%` : '—'}</td>
                        </tr>
                      )
                    })}</tbody>
                  </table>
                )}
              </div>
            )}</Block>
          </PanelBoundary>
        </div>
      </div>
    </div>
  )
}
