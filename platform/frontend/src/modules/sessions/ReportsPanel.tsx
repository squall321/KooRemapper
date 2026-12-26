// 낙하/충격 리포트(deep/sphere/impact) 인제스트·요약·최악케이스·DataHub 등재 패널.
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Upload, Trash2, ChevronRight, FileBarChart, ExternalLink, UploadCloud, Pencil, Maximize2, X } from 'lucide-react'
import {
  attachReportScenario, deleteReport, getReport, ingestReport, listReportCases, listReports, reportIntake,
  patchReportMeta, publishReportToDatahub, reportHtmlBlobUrl,
} from '@/shared/api/endpoints'
import type { Report, ReportCase, ReportListItem, SessionFile } from '@/shared/api/types'
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, Input, Spinner } from '@/shared/ui/ui'
import { errorMessage } from '@/shared/api/client'
import { ConfirmDialog } from '@/shared/components/ConfirmDialog'
import { ReportAnalysis } from './ReportAnalysis'
import { CaePanel } from './CaePanel'
import { RevisionPanel } from './RevisionPanel'
import { ReportVisuals } from './ReportVisuals'
import { ReportOverview } from '@/modules/reports/ReportOverview'
import { WorstCases } from '@/modules/reports/WorstCases'
import { doeName, fmtDrop, reportUnits } from '@/modules/reports/units'
import { sig } from '@/shared/lib/quantity'
import { FactList, type Fact } from '@/shared/components/FactList'
import { Tabs, type TabDef } from '@/shared/components/Tabs'
import { QueryError } from '@/shared/components/QueryError'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'
import { SeverityBadge } from '@/shared/components/Labels'
import { REPORT_KIND_LABEL } from '@/shared/lib/labels'
import axios from 'axios'
import type { UploadProgress } from '@/shared/api/endpoints'
import { UploadBar } from '@/shared/components/UploadBar'
import { CampaignRunFields } from '@/modules/campaigns/CampaignRunFields'
import { ReportRunPanel } from '@/modules/campaigns/ReportRunPanel'
import { ReportAttach } from './ReportAttach'

// readOnly — 공유받은 세션(같은 그룹 보기): 리포트 · 분석은 그대로 보고, 올리기 · 반입 · 지우기 · 메타 · 개정 · 게시 · 꾸러미는 숨긴다
export function ReportsPanel({ sessionId, files = [], readOnly = false }: { sessionId: string; files?: SessionFile[]; readOnly?: boolean }) {
  const qc = useQueryClient()
  const inputRef = useRef<HTMLInputElement>(null)
  const [openId, setOpenId] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [pendingDelete, setPendingDelete] = useState<ReportListItem | null>(null)

  const reports = useQuery({ queryKey: ['reports', sessionId], queryFn: () => listReports(sessionId) })

  // 올리기 진행 · 멈추기 — 리포트 HTML 은 수백 MB 까지 간다(올리는 동안 멈춘 화면처럼 보이지 않게)
  const [prog, setProg] = useState<UploadProgress | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const track = (size: number) => {
    const ac = new AbortController()
    abortRef.current = ac
    setProg({ loaded: 0, total: size || null })
    return { onProgress: setProg, signal: ac.signal }
  }
  const failed = (e: unknown) => setErr(axios.isCancel(e) ? '올리기를 멈췄습니다.' : errorMessage(e))
  const settled = () => { setProg(null); abortRef.current = null }
  const upload = useMutation({
    mutationFn: (f: File) => ingestReport(sessionId, f, undefined, track(f.size)),
    onSuccess: (r) => { setErr(null); setOpenId(r.id); qc.invalidateQueries({ queryKey: ['reports', sessionId] }) },
    onError: failed,
    onSettled: settled,
  })
  const del = useMutation({
    mutationFn: (id: string) => deleteReport(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['reports', sessionId] }); setOpenId(null) },
    onError: (e) => setErr(errorMessage(e)),
  })
  // 원샷 반입 — 리포트 + 원본 K파일(+과제명)을 한 번에(.gz 가능).
  const [showIntake, setShowIntake] = useState(false)
  const [rptFile, setRptFile] = useState<File | null>(null)
  const [kFile, setKFile] = useState<File | null>(null)
  const [proj, setProj] = useState('')
  // 반입 칸(선택) — 이름표 · 종류(비우면 자동 판별) · 개발 단계 · 설계안 · DOE · 초점 · 시뮬 조건(MCP ingest_report 와 같은 칸)
  const blankMeta = { label: '', kind: '', dev_rev: '', variation: '', doe: '', focus: '' }
  const [meta, setMeta] = useState(blankMeta)
  const [scenFile, setScenFile] = useState<File | null>(null)
  const setM = (k: keyof typeof blankMeta) => (e: { target: { value: string } }) => setMeta((m) => ({ ...m, [k]: e.target.value }))
  // 캠페인 런의 것으로 받기(선택) — 캠페인과 런 열쇠를 함께 보낸다
  const [campId, setCampId] = useState('')
  const [runKey, setRunKey] = useState('')
  const [note, setNote] = useState<string | null>(null)
  const intake = useMutation({
    mutationFn: (v: { file: File; kfile: File | null; project: string; campaign: string; runKey: string }) =>
      reportIntake({ file: v.file, kfile: v.kfile, scenario: scenFile, session_id: sessionId, project: v.project || undefined,
                     label: meta.label.trim() || undefined, kind: meta.kind || undefined, dev_rev: meta.dev_rev.trim() || undefined,
                     variation: meta.variation.trim() || undefined, doe: meta.doe.trim() || undefined, focus: meta.focus.trim() || undefined,
                     campaign_id: v.campaign || undefined, run_key: v.campaign ? v.runKey : undefined },
                   track(v.file.size + (v.kfile?.size ?? 0) + (scenFile?.size ?? 0))),
    onSuccess: (r) => {
      setErr(null); setOpenId(r.report_id); setShowIntake(false)
      setRptFile(null); setKFile(null); setProj(''); setMeta(blankMeta); setScenFile(null)
      setNote(r.ingest_state === 'skipped' ? `런 ${r.run_key} 은 같은 내용의 리포트를 이미 가졌습니다 — 건너뛰었습니다.`
        : r.ingest_state === 'received' ? `캠페인 런 ${r.run_key} 의 리포트로 받았습니다.` : null)
      setCampId(''); setRunKey('')
      qc.invalidateQueries({ queryKey: ['reports', sessionId] })
    },
    onError: failed,
    // 캠페인 런으로 냈으면 받았든 거절됐든(까닭이 런에 남는다) 그 캠페인의 조회를 새로
    onSettled: (_r, _e, v) => {
      settled()
      if (v.campaign) qc.invalidateQueries({ predicate: (q) => String(q.queryKey[0]).startsWith('campaign') && q.queryKey[1] === v.campaign })
    },
  })

  return (
    <Card>
      <CardHeader className="flex items-center justify-between">
        <span className="font-medium text-sm flex items-center gap-2">
          <FileBarChart size={14} className="text-primary" /> 낙하/충격 리포트 ({reports.data?.length ?? '–'})
        </span>
        <input ref={inputRef} type="file" accept=".html,.htm" hidden onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) upload.mutate(f)
          e.target.value = ''
        }} />
        {!readOnly && <div className="flex items-center gap-1">
          <Button size="sm" variant="ghost" onClick={() => setShowIntake((v) => !v)}>+ K 한 번에</Button>
          <Button size="sm" variant="primary" onClick={() => inputRef.current?.click()} disabled={upload.isPending}>
            {upload.isPending ? <Spinner /> : <Upload size={14} />} 리포트 업로드
          </Button>
        </div>}
      </CardHeader>
      <CardBody className="p-0">
        {(upload.isPending || intake.isPending) && (
          <UploadBar progress={prog} label="리포트를 올리는 중" onCancel={() => abortRef.current?.abort()} />
        )}
        {err && <div role="alert" className="px-3 py-2 text-xs text-danger border-b border-border whitespace-pre-wrap">{err}</div>}
        {note && !err && <div role="status" className="px-3 py-2 text-xs text-success border-b border-border">{note}</div>}
        {showIntake && (
          <div className="px-3 py-2 border-b border-border space-y-1.5 text-xs bg-muted/5" role="group" aria-label="리포트 한 번에 반입">
            <div className="text-muted">리포트 + 원본 K파일을 한 번에 반입 — 세션·링크까지 자동. 대용량은 .gz 로, 결과 이미지가 딸린 리포트는 번들(.zip · .tar.gz)로.</div>
            <label className="flex items-center gap-2">
              <span className="w-12 shrink-0 text-muted">리포트</span>
              {/* 서버(POST /reports/intake)가 받는 꼴 — 리포트 HTML(.gz) 또는 번들(.zip · .tar · .tar.gz · .tgz) */}
              <input type="file" accept=".html,.htm,.gz,.zip,.tar,.tar.gz,.tgz" className="text-xs min-w-0"
                     onChange={(e) => setRptFile(e.target.files?.[0] ?? null)} />
            </label>
            <label className="flex items-center gap-2">
              <span className="w-12 shrink-0 text-muted">K파일</span>
              <input type="file" accept=".k,.key,.dyn,.gz" className="text-xs min-w-0"
                     onChange={(e) => setKFile(e.target.files?.[0] ?? null)} />
            </label>
            <label className="flex items-center gap-2">
              <span className="w-12 shrink-0 text-muted">과제명</span>
              <input value={proj} onChange={(e) => setProj(e.target.value)} placeholder="선택"
                     className="border border-border rounded px-1 py-0.5 bg-transparent text-xs flex-1" />
            </label>
            {/* 반입 칸(선택) — 비우면 보내지 않는다(종류는 자동 판별 · 과제와 개발 단계가 함께 있으면 반입 때 개정에 잇는다) */}
            <div className="grid gap-x-3 gap-y-1.5 sm:grid-cols-2">
              <label className="flex items-center gap-2"><span className="w-12 shrink-0 text-muted">이름표</span>
                <input value={meta.label} onChange={setM('label')} placeholder="선택 · 목록에 보일 이름" maxLength={255} className="border border-border rounded px-1 py-0.5 bg-transparent text-xs flex-1 min-w-0" /></label>
              <label className="flex items-center gap-2"><span className="w-12 shrink-0 text-muted">종류</span>
                <select value={meta.kind} onChange={setM('kind')} className="border border-border rounded px-1 py-0.5 bg-surface text-xs flex-1 min-w-0">
                  <option value="">자동 판별</option>
                  {(['sphere', 'impact', 'deep'] as const).map((k) => <option key={k} value={k}>{REPORT_KIND_LABEL[k]}</option>)}
                </select></label>
              <label className="flex items-center gap-2"><span className="w-12 shrink-0 text-muted">개발 단계</span>
                <input value={meta.dev_rev} onChange={setM('dev_rev')} placeholder="dv1 · pv2 · pre · mp" maxLength={8} className="border border-border rounded px-1 py-0.5 bg-transparent text-xs flex-1 min-w-0" /></label>
              <label className="flex items-center gap-2"><span className="w-12 shrink-0 text-muted">설계안</span>
                <input value={meta.variation} onChange={setM('variation')} placeholder="선택" maxLength={64} className="border border-border rounded px-1 py-0.5 bg-transparent text-xs flex-1 min-w-0" /></label>
              <label className="flex items-center gap-2"><span className="w-12 shrink-0 text-muted">DOE</span>
                <input value={meta.doe} onChange={setM('doe')} placeholder="study 또는 study:case" maxLength={128} className="border border-border rounded px-1 py-0.5 bg-transparent text-xs flex-1 min-w-0" /></label>
              <label className="flex items-center gap-2"><span className="w-12 shrink-0 text-muted">초점</span>
                <input value={meta.focus} onChange={setM('focus')} placeholder="예 camera-detail" maxLength={64} className="border border-border rounded px-1 py-0.5 bg-transparent text-xs flex-1 min-w-0" /></label>
            </div>
            <label className="flex items-center gap-2">
              <span className="w-12 shrink-0 text-muted">시뮬 조건</span>
              <input type="file" accept=".json,.gz" className="text-xs min-w-0" onChange={(e) => setScenFile(e.target.files?.[0] ?? null)} />
              <span className="text-muted">scenario.json(선택 — 조건을 요약하고 template 으로 K파일을 잇습니다)</span>
            </label>
            <CampaignRunFields compact campaignId={campId} runKey={runKey} onCampaign={setCampId} onRunKey={setRunKey} />
            {campId && !runKey && <div className="text-warning">캠페인 런으로 받으려면 런 열쇠를 고르십시오.</div>}
            <div className="flex gap-2 pt-0.5">
              <Button size="sm" variant="primary" disabled={!rptFile || intake.isPending || (!!campId && !runKey)}
                      onClick={() => rptFile && intake.mutate({ file: rptFile, kfile: kFile, project: proj, campaign: campId, runKey })}>
                {intake.isPending ? <Spinner /> : <Upload size={14} />} 반입
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setShowIntake(false)}>취소</Button>
            </div>
          </div>
        )}
        {reports.isLoading ? (
          <div className="p-6 text-center"><Spinner /></div>
        ) : reports.isError ? (
          <QueryError className="m-3" error={reports.error} onRetry={() => reports.refetch()} what="리포트 목록을 불러오지 못했습니다" />
        ) : !reports.data?.length ? (
          <EmptyState title="아직 리포트가 없습니다" hint="낙하 · 충격 리포트 HTML 을 올리면 어느 파트가 어느 방향에서 나쁜지부터 보입니다." />
        ) : (
          <ul className="divide-y divide-border">
            {reports.data.map((r) => (
              <li key={r.id} className="text-sm">
                <div className="flex items-center gap-2 px-3 py-2">
                  <button onClick={() => setOpenId(openId === r.id ? null : r.id)} className="text-muted" aria-expanded={openId === r.id} aria-label={`${r.label ?? r.project_name ?? r.id} ${openId === r.id ? '접기' : '펼치기'}`}>
                    <ChevronRight size={14} className={openId === r.id ? 'rotate-90 transition' : 'transition'} />
                  </button>
                  <Badge tone="running">{REPORT_KIND_LABEL[r.kind] ?? r.kind}</Badge>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{r.label ?? r.project_name ?? r.id}</span>
                    <span className="block truncate text-xs text-muted">
                      {[`${r.n_cases.toLocaleString('en-US')} 케이스`, r.drop_height != null && `${fmtDrop(r.drop_height)} 낙하`,
                        r.worst_stress != null && `최대 응력 ${Math.round(r.worst_stress) >= 10 ? Math.round(r.worst_stress).toLocaleString('en-US') : sig(r.worst_stress)} ${r.stress_unit ?? 'MPa'}`].filter(Boolean).join(' · ')}
                    </span>
                  </span>
                  {r.max_severity && <SeverityBadge severity={r.max_severity} />}
                  {/* 리포트 화면 — 넓은 화면 · 탭이 주소에 남아 링크로 건넬 수 있다 */}
                  <Link to={`/reports/${r.id}`} className="text-muted hover:text-primary" aria-label={`리포트 ${r.label ?? r.id} 화면으로 열기`} title="리포트 화면으로 열기">
                    <Maximize2 size={13} aria-hidden />
                  </Link>
                  {!readOnly && (
                    <button className="text-muted hover:text-danger" onClick={() => setPendingDelete(r)} aria-label={`리포트 ${r.label ?? r.id} 삭제`} title="삭제">
                      <Trash2 size={13} />
                    </button>
                  )}
                </div>
                {openId === r.id && <div className="border-t border-border bg-bg/60 px-3 py-4 sm:px-4"><ReportBody sessionId={sessionId} reportId={r.id} files={files} readOnly={readOnly} /></div>}
              </li>
            ))}
          </ul>
        )}
      </CardBody>
      <ConfirmDialog
        open={!!pendingDelete}
        title="리포트 삭제"
        message={`'${pendingDelete?.label ?? pendingDelete?.id}' 리포트를 삭제하시겠습니까? 원본 HTML 과 분석 결과도 함께 지워지고 되돌릴 수 없습니다.`}
        confirmLabel="삭제"
        danger
        onConfirm={() => { if (pendingDelete) del.mutate(pendingDelete.id); setPendingDelete(null) }}
        onCancel={() => setPendingDelete(null)}
      />
    </Card>
  )
}

/** 지금 보는 자리 — 갈래(view) · 분석 갈래 안의 갈래(tab) · 지도에서 볼 파트. 리포트 화면은 이것을 주소에 둔다 */
export interface ReportNav { view?: string | null; tab?: string | null; part?: number | null }

/** 리포트 한 건의 본문 — 개요 · 방향(위치) 지도 · 케이스 · 분석 · 자료와 설정. 원본 보기는 어느 갈래에서나 연다.
 *  세션 화면의 펼침과 리포트 화면(/reports/:id)이 함께 쓴다. nav · onNav 를 주면 보는 자리가 주소에 산다. */
export function ReportBody({ sessionId, reportId, files, readOnly, nav: given, onNav }: {
  sessionId: string; reportId: string; files: SessionFile[]; readOnly: boolean; nav?: ReportNav; onNav?: (n: ReportNav) => void
}) {
  const [local, setLocal] = useState<ReportNav>({})
  const nav = given ?? local, go = onNav ?? setLocal
  // 분석을 떠났다 돌아오면 보던 표로 — 주소의 tab 은 분석을 볼 때만 있다
  const [lastTab, setLastTab] = useState<string | null>(nav.tab ?? null)
  const goTab = (tab: string) => { setLastTab(tab); go({ view: 'analysis', tab }) }
  const report = useQuery<Report>({ queryKey: ['report', reportId], queryFn: () => getReport(reportId) })
  // 분석 탭(파트 시계열)의 케이스 고르기에 쓰는 최대 응력 상위 10 — 최악 케이스 표는 WorstCases 가 지표 · 쪽을 따로 고른다
  const cases = useQuery<ReportCase[]>({
    queryKey: ['report-cases', reportId], queryFn: () => listReportCases(reportId, 'max_stress', 'desc', 10),
  })
  const [htmlUrl, setHtmlUrl] = useState<string | null>(null)
  const [htmlErr, setHtmlErr] = useState<unknown>(null)
  const [htmlBusy, setHtmlBusy] = useState(false)
  // blob URL 은 교체·언마운트 시 해제(메모리 누수 방지).
  useEffect(() => () => { if (htmlUrl) URL.revokeObjectURL(htmlUrl) }, [htmlUrl])
  // ★틀에 붙인 직후 거둔다(12-12 긴급 고침 · 콘솔 검토 D2). 이 주소는 콘솔과 같은 원천이라 살아 있으면 리포트가 제 주소(location.href)를
  //   보여 주며 「새 탭에 여십시오」 할 수 있다 — 새 탭은 sandbox 없는 맨 위 창이라 리포트가 로그인 토큰을 읽는다. 틀은 붙을 때 주소를 이미
  //   풀어 문서를 받으므로 거둬도 그대로 그려진다(재 봄 — 붙인 즉시 · 0 · 1 초 모두). load 를 기다리면 늦다(load 를 끝없이 늦추는 리포트).
  //   리포트는 클립보드를 바꿀 수 있어(복사 허용 — 12-05) 제 주소를 클립보드에 써 둘 수도 있다 — 그 사슬도 이 거두기가 닫는다(검토 D3 · 12-12).
  useEffect(() => {
    if (!htmlUrl) return
    const t = window.setTimeout(() => URL.revokeObjectURL(htmlUrl), 1000)
    return () => window.clearTimeout(t)
  }, [htmlUrl])
  // 틀이 떨어지는 갈래(아래 — 리포트 질의 실패면 본문이 오류 상자로 바뀌어 틀이 빠진다)에서는 리포트 주소를 비운다. 주소는 붙인 직후 거뒀으므로
  // 「다시 시도」 로 본문이 돌아올 때 같은 주소로 틀을 다시 붙이면 빈 틀(chrome-error)이었다 — 비워 두면 「원본 리포트 보기」 를 다시 눌러 새로
  // 연다(콘솔 검토 10차 D3 · 사용자 결정 12-13 Q-c 「틀이 떨어지는 갈래에서 리포트 주소를 비워, 다시 누르면 새로 열리게 한다.」). 받기(openHtml)가
  // 오류 상자 뒤에서 끝나 주소가 다시 서는 갈래도 비운다 — 그 주소는 1 초 뒤 거둬져 「다시 시도」 에 빈 틀로 붙었다(콘솔 검토 11차 D2)
  const frameDropped = report.isError || !report.data
  useEffect(() => { if (frameDropped && htmlUrl) setHtmlUrl(null) }, [frameDropped, htmlUrl])
  // 원본 보기 — 실패(없는 파일 · 권한 · 끊김)를 화면에 말한다(예전엔 조용히 아무것도 안 열렸다)
  const openHtml = async (fileId: number) => {
    setHtmlErr(null)
    setHtmlBusy(true)
    try { setHtmlUrl(await reportHtmlBlobUrl(sessionId, fileId)) } catch (e) { setHtmlErr(e) } finally { setHtmlBusy(false) }
  }

  if (report.isLoading) return <div className="px-4 py-3"><Spinner /></div>
  if (report.isError || !report.data) {
    return <div className="px-4 py-3"><QueryError error={report.error} onRetry={() => report.refetch()} what="리포트를 불러오지 못했습니다" /></div>
  }
  const r = report.data
  const em = (r.eng_meta ?? {}) as { project?: string; dev_revision?: { code?: string }; design_variation?: string }
  const kfileName = files.find((f) => f.id === r.source_kfile_id)?.filename

  const units = reportUnits(r)
  const project = em.project ?? r.project_name
  const facts: Fact[] = [
    ...(project ? [{ name: '과제', value: project, sub: [em.dev_revision?.code, em.design_variation && `설계안 ${em.design_variation}`, r.focus].filter(Boolean).join(' · ') || null }] : []),
    ...(r.drop_height != null ? [{ name: '낙하 높이', value: fmtDrop(r.drop_height) }] : []),
    { name: '케이스', value: `${r.n_cases.toLocaleString('en-US')}개`, sub: r.doe_strategy ? doeName(r.doe_strategy) : null },
    { name: '파트', value: `${(r.parts?.length ?? 0).toLocaleString('en-US')}개`, sub: kfileName ? `덱 ${kfileName}` : null },
    ...(r.max_severity ? [{ name: '가장 무거운 소견', value: <SeverityBadge severity={r.max_severity} /> }] : []),
  ]
  const tabs: TabDef[] = [
    { key: 'overview', label: '개요', panel: (
      <div className="space-y-4">
        <PanelBoundary name="캠페인 런" resetKey={r.id}><ReportRunPanel reportId={r.id} /></PanelBoundary>
        <PanelBoundary name="개요" resetKey={r.id}><ReportOverview report={r} onMap={(part) => go({ view: 'map', part })} /></PanelBoundary>
      </div>) },
    ...(r.kind === 'deep' ? [] : [{ key: 'map', label: r.kind === 'impact' ? '위치 지도' : '방향 지도', panel: (
      <Card><CardBody><PanelBoundary name="지도" resetKey={r.id}><ReportVisuals key={nav.part ?? 'worst'} report={r} part={nav.part} /></PanelBoundary></CardBody></Card>) }]),
    { key: 'cases', label: '케이스', count: r.n_cases, panel: (
      <Card><CardBody><PanelBoundary name="최악 케이스" resetKey={r.id}><WorstCases reportId={r.id} nCases={r.n_cases} units={units} /></PanelBoundary></CardBody></Card>) },
    { key: 'analysis', label: '분석', panel: (
      <PanelBoundary name="결과 분석" resetKey={r.id}><ReportAnalysis report={r} cases={cases.data ?? []} tab={nav.tab ?? lastTab} onTab={goTab} /></PanelBoundary>) },
    { key: 'setup', label: '자료 · 설정', panel: (
      <div className="grid items-start gap-4 text-[13px] lg:grid-cols-2">
        <Card>
          <CardHeader><h2 className="text-base font-semibold">이 리포트의 자료</h2></CardHeader>
          <CardBody className="space-y-3">
            <p><span className="text-muted">원본 덱 </span>{kfileName ?? '이어 두지 않았습니다'}</p>
            <p><span className="text-muted">시뮬 조건 </span>{scenarioLabel(r.scenario) ?? 'scenario.json 을 붙이지 않았습니다'}</p>
            {!readOnly && (
              <>
                {/* key: 메타/링크가 갱신되면 리마운트해 편집기·프리필 상태가 낡지 않게 한다 */}
                <MetaEditor key={`meta|${metaKey(r)}`} report={r} files={files} />
                {/* CAD · 렌더 묶음 붙이기 — 리포트 주인만(서버도 소유자만 받는다) */}
                <PanelBoundary name="묶음 붙이기" resetKey={reportId}><ReportAttach reportId={reportId} files={files} cad={r.cad ?? null} /></PanelBoundary>
                <PublishDatahub key={`hub|${metaKey(r)}`} reportId={reportId}
                                defaultProject={em.project ?? ''}
                                defaultStage={em.dev_revision?.code ?? ''}
                                defaultVariation={em.design_variation ?? ''} defaultDoe={doeText(r)} />
              </>
            )}
          </CardBody>
        </Card>
        {/* 개정 — 어긋남을 보여 주고 사람이 확정한다. 서버가 조용히 맞추지 않은 것을 화면이 받아 보여 주는 자리다(안 보여 주면 "말했다" 는
            사실에 의미가 없다). 리포트 주인에게만 열린다(서버) — 공유받은 쪽은 칸째 그리지 않는다 */}
        {!readOnly && <Card><CardBody><PanelBoundary name="개정" resetKey={reportId}><RevisionPanel reportId={reportId} /></PanelBoundary></CardBody></Card>}
        <Card className="lg:col-span-2"><CardBody><PanelBoundary name="해석 온톨로지" resetKey={reportId}><CaePanel reportId={reportId} readOnly={readOnly} /></PanelBoundary></CardBody></Card>
      </div>) },
  ]

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <FactList rows={facts} />
        {r.source_file_id != null && (
          <div className="flex gap-2">
            {htmlUrl && <Button size="sm" variant="ghost" onClick={() => setHtmlUrl(null)}><X size={14} aria-hidden /> 원본 닫기</Button>}
            <Button size="sm" disabled={htmlBusy} onClick={() => openHtml(r.source_file_id!)}>
              {htmlBusy ? <Spinner /> : <ExternalLink size={14} aria-hidden />} 원본 리포트 보기
            </Button>
          </div>
        )}
      </div>
      {htmlErr != null && <QueryError error={htmlErr} onRetry={() => openHtml(r.source_file_id!)} what="원본 리포트를 열지 못했습니다" />}
      {htmlUrl && <ReportHtmlFrame url={htmlUrl} />}
      <Tabs id={`report-${r.id}`} label="리포트 보기" tabs={tabs} value={nav.view ?? (nav.tab ? 'analysis' : 'overview')}
            onChange={(view) => go(view === 'analysis' && lastTab ? { view, tab: lastTab } : { view })} />
    </div>
  )
}

/** 원본 리포트 HTML — 격리된 틀(sandbox)에서 연다. 리포트는 남이 올린 HTML 이고 blob 주소는 콘솔과 같은 원천이라, 가두지 않으면 리포트 안
 *  스크립트가 localStorage 의 로그인 토큰과 부모 창(콘솔)에 닿는다(검토 12-04 · 사용자 결정 「sandbox 로 가둔다」). allow-same-origin 은
 *  주지 않는다 — 리포트는 불투명 원천에서 돌아 저장소 · 부모 창 · 콘솔 API 에 닿지 못한다. allow-scripts 는 그림 · 탭을 그리는 데, allow-downloads
 *  는 리포트 안 내려받기 단추(구면 360 영상 · 렌더 설정 YAML)에 — 재 보니 없으면 막혔다(12-04). allow-modals 는 주지 않는다 — 있으면 리포트가
 *  손짓 없이도 alert · confirm · prompt 창을 콘솔 위에 띄워(틀이 아니라 탭을 덮는 브라우저 창) 「세션이 만료되었습니다 — 비밀번호를 넣으십시오」
 *  꼴로 값을 받아 낼 수 있었다(콘솔 검토 D1 · 사용자 결정 12-12 「뺀다」 — 12-05 에 더했던 값이고 운영에는 없던 값). 없으면 셋 다 조용히
 *  버려진다(prompt 는 null · confirm 은 false · alert 는 바로 돌아온다) — 리포트의 webm 저장 뒤 안내 창만 뜨지 않고 저장은 된다(재 봄 12-12 —
 *  mp4 를 녹화하는 브라우저는 안내 창을 아예 부르지 않는다).
 *  allow="clipboard-write"(sandbox 토큰이 아니라 권한 정책)는 리포트의 「복사」(navigator.clipboard.writeText)에 — 없으면 브라우저가 막았다
 *  (사용자 결정 12-05). 그래서 리포트가 클립보드를 바꿀 수 있다 — 틀 안을 누르면(사람의 손짓) 「복사」 단추가 아니어도 쓴다(콘솔 검토 D3 ·
 *  사용자 결정 12-12 「12-05 결정 그대로 둔다」 — 화면 글이 그렇게 말한다). 리포트가 제 blob 주소를 클립보드에 써 「새 탭에 붙이십시오」 하는
 *  토큰 사슬은 주소를 붙인 직후 거둬 닫는다(ReportBody 의 1 초 거두기). 쓰기만 넘긴다 — clipboard-read 는 넘기지 않아 리포트가 클립보드를
 *  읽지는 못한다. 원천은 그대로 불투명(null)이다. 「복사」 는 콘솔을 https · localhost 로 열었을 때만 된다(아니면 브라우저에 navigator.clipboard 가
 *  아예 없다 — sandbox 와 무관한 규칙). 새 창은 주지 않는다(allow-popups — blob 주소 문서의 상대 주소 링크는 어차피 풀리지 않는다).
 *  referrerpolicy="no-referrer" — blob 주소로의 이동은 같은 원천이라 리포트의 document.referrer 에 콘솔 주소(세션 · 리포트 id)가 실렸다(보안 검토
 *  R7 · 사용자 결정 12-12). 콘솔 문서의 Referrer-Policy(same-origin)로는 막히지 않는다 — 틀 속성으로 끊는다. */
export function ReportHtmlFrame({ url }: { url: string }) {
  return (
    <div className="space-y-1">
      <p className="text-[11px] text-muted">원본 리포트는 격리된 틀에서 엽니다 — 리포트 안 스크립트는 콘솔의 로그인 · 저장소에 닿지 못합니다. 리포트의 내려받기 · 「복사」 단추는 됩니다(「복사」 는 브라우저 규칙에 따라 https · localhost 주소에서만 됩니다) — 그래서 리포트가 클립보드를 바꿀 수 있습니다(틀 안을 누르면 「복사」 단추가 아니어도). 리포트가 띄우는 알림 · 확인 · 입력 창은 열리지 않습니다(구면 360 영상 저장은 되고 그 뒤 안내 창만 뜨지 않습니다).</p>
      <iframe title="report" sandbox="allow-scripts allow-downloads" allow="clipboard-write" referrerPolicy="no-referrer" src={url} className="w-full h-[480px] border border-border rounded bg-white" />
    </div>
  )
}

/** 메타 상태 키 — 이 값이 바뀌면 편집기/등재폼을 리마운트해 낡은 state 를 버린다. */
function metaKey(r: Report): string {
  const em = (r.eng_meta ?? {}) as { project?: string; dev_revision?: { code?: string }; design_variation?: string }
  return [em.project ?? '', em.dev_revision?.code ?? '', em.design_variation ?? '',
          r.focus ?? '', r.source_kfile_id ?? '', r.scenario_file_id ?? '', r.label ?? '', doeText(r)].join('|')
}

/** 수동 메타의 DOE 참조 — eng_meta.doe {study, case?} → 「study」 · 「study:case」(비면 빈 글) */
function doeText(r: Report): string {
  const d = (r.eng_meta ?? {}).doe as { study?: string; case?: string } | undefined
  return d?.study ? (d.case ? `${d.study}:${d.case}` : d.study) : ''
}

/** 시뮬 조건 요약 한 줄 — scenario.json 요약(source_type·tolerance·예상 run). */
function scenarioLabel(scenario: Record<string, unknown> | null | undefined): string | null {
  const sc = (scenario as { scenarios?: Array<Record<string, unknown>> } | null)?.scenarios?.[0]
  if (!sc) return null
  const parts: string[] = []
  if (sc.source_type) parts.push(String(sc.source_type))
  const tol = sc.tolerance as { doe_count?: number; doe_type?: string } | null
  if (tol?.doe_count) parts.push(`섭동 ×${tol.doe_count}${tol.doe_type ? ` (${tol.doe_type})` : ''}`)
  if (sc.expected_runs != null) parts.push(`예상 ${sc.expected_runs} run`)
  return parts.length ? parts.join(' · ') : null
}

/** 이름표 · 과제명 · rev · 설계안 · DOE · 초점 · 원본 K파일 · scenario.json 수동 설정 — 접힌 편집기(MCP update_report_meta 와 같은 칸 · 비우고 저장하면 그 칸을 지운다). */
function MetaEditor({ report, files }: { report: Report; files: SessionFile[] }) {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const em = (report.eng_meta ?? {}) as { project?: string; dev_revision?: { code?: string }; design_variation?: string }
  const [project, setProject] = useState(em.project ?? '')
  const [devRev, setDevRev] = useState(em.dev_revision?.code ?? '')
  const [variation, setVariation] = useState(em.design_variation ?? '')
  const [focus, setFocus] = useState(report.focus ?? '')
  const [label, setLabel] = useState(report.label ?? '')
  const [doe, setDoe] = useState(doeText(report))
  const [kfileId, setKfileId] = useState<string>(report.source_kfile_id != null ? String(report.source_kfile_id) : '')
  const [err, setErr] = useState<string | null>(null)
  const scenRef = useRef<HTMLInputElement>(null)
  const kFiles = files.filter((f) => /\.(k|key|dyn|dynain|inc)$/i.test(f.filename))

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['report', report.id] })
    qc.invalidateQueries({ queryKey: ['reports', report.session_id] })
  }
  const save = useMutation({
    // ""=삭제 시맨틱 — 칸을 비우고 저장하면 그 필드가 지워진다(조용한 no-op 방지).
    mutationFn: () => patchReportMeta(report.id, {
      label, project, dev_rev: devRev, variation, doe, focus,
      ...(kfileId ? { kfile_id: Number(kfileId) } : {}),
    }),
    onSuccess: () => { setErr(null); setOpen(false); refresh() },
    onError: (e) => setErr(errorMessage(e)),
  })
  const attach = useMutation({
    mutationFn: (f: File) => attachReportScenario(report.id, f),
    onSuccess: () => { setErr(null); refresh() },
    onError: (e) => setErr(errorMessage(e)),
  })

  if (!open) {
    return (
      <Button size="sm" variant="ghost" onClick={() => setOpen(true)}>
        <Pencil size={12} aria-hidden /> 과제/조건 설정
      </Button>
    )
  }
  return (
    <div className="rounded border border-border p-2 space-y-2">
      <div className="flex items-center gap-2 flex-wrap">
        <Input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="이름표" aria-label="이름표" maxLength={255} className="w-40 text-xs" />
        <Input value={project} onChange={(e) => setProject(e.target.value)} placeholder="과제명 (S26-X)" aria-label="과제명" className="w-28 text-xs" />
        <Input value={devRev} onChange={(e) => setDevRev(e.target.value)} placeholder="rev (dv1)" aria-label="개발 단계" className="w-20 text-xs" />
        <Input value={variation} onChange={(e) => setVariation(e.target.value)} placeholder="설계안" aria-label="설계안" className="w-20 text-xs" />
        <Input value={doe} onChange={(e) => setDoe(e.target.value)} placeholder="DOE (study:case)" aria-label="DOE" maxLength={128} className="w-32 text-xs" />
        <Input value={focus} onChange={(e) => setFocus(e.target.value)} placeholder="초점(camera-detail)" aria-label="초점" className="w-32 text-xs" />
        <select value={kfileId} onChange={(e) => setKfileId(e.target.value)} aria-label="원본 K파일"
                className="h-8 rounded border border-border bg-surface px-2 text-xs">
          <option value="">원본 K파일 선택…</option>
          {kFiles.map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
        </select>
        <input ref={scenRef} type="file" accept=".json" hidden onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) attach.mutate(f)
          e.target.value = ''
        }} />
        <Button size="sm" variant="ghost" onClick={() => scenRef.current?.click()} disabled={attach.isPending}>
          {attach.isPending ? <Spinner /> : 'scenario.json 첨부'}
        </Button>
        <Button size="sm" variant="primary" onClick={() => save.mutate()} disabled={save.isPending}>
          {save.isPending ? <Spinner /> : '저장'}
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>닫기</Button>
      </div>
      {err && <div className="text-danger whitespace-pre-wrap">{err}</div>}
      <div className="text-muted">scenario.json 을 첨부하면 시뮬 조건이 요약되고 template(.k 이름)으로 원본 K파일이 자동 연결됩니다.</div>
    </div>
  )
}

function PublishDatahub({ reportId, defaultProject, defaultStage = 'dv1', defaultVariation = '', defaultDoe = '' }:
  { reportId: string; defaultProject: string; defaultStage?: string; defaultVariation?: string; defaultDoe?: string }) {
  const [open, setOpen] = useState(false)
  const [project, setProject] = useState(defaultProject)
  const [stage, setStage] = useState(defaultStage)
  // 설계안 · DOE · 단위계 · 제목(MCP publish_report_to_datahub 와 같은 칸) — 설계안 · DOE · 제목은 비우면 보내지 않는다(서버가 메타 · 기본 제목)
  const [variation, setVariation] = useState(defaultVariation)
  const [doe, setDoe] = useState(defaultDoe)
  const [unit, setUnit] = useState('mm-t-s')
  const [title, setTitle] = useState('')
  const [result, setResult] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const pub = useMutation({
    mutationFn: () => publishReportToDatahub(reportId, {
      project, stage, unit: unit.trim() || 'mm-t-s',
      ...(variation.trim() ? { variation: variation.trim() } : {}), ...(doe.trim() ? { doe: doe.trim() } : {}), ...(title.trim() ? { title: title.trim() } : {}),
    }),
    onSuccess: (res) => { setErr(null); setResult(res.record_id) },
    onError: (e) => setErr(errorMessage(e)),
  })

  if (!open) {
    return <Button size="sm" variant="ghost" onClick={() => setOpen(true)}><UploadCloud size={13} /> DataHub 등재</Button>
  }
  return (
    <div className="flex items-center gap-2 flex-wrap w-full">
      {/* 비워도 등재 가능 — 서버가 리포트에 설정된 과제 메타(eng_meta)로 폴백한다 */}
      <Input value={project} onChange={(e) => setProject(e.target.value)} placeholder="과제(비우면 메타)" aria-label="등재 과제" className="w-28 text-xs" />
      <Input value={stage} onChange={(e) => setStage(e.target.value)} placeholder="rev(비우면 메타)" aria-label="등재 개발 단계" className="w-24 text-xs" />
      <Input value={variation} onChange={(e) => setVariation(e.target.value)} placeholder="설계안(비우면 메타)" aria-label="등재 설계안" className="w-28 text-xs" />
      <Input value={doe} onChange={(e) => setDoe(e.target.value)} placeholder="DOE(비우면 메타)" aria-label="등재 DOE" className="w-28 text-xs" />
      <Input value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="mm-t-s" aria-label="단위계 표지" title="첨부 설명 · unit_system 에 그대로 싣습니다(값을 바꾸지 않습니다)" className="w-24 text-xs" />
      <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="제목(비우면 기본)" aria-label="레코드 제목" className="w-44 text-xs" />
      <Button size="sm" variant="primary" onClick={() => pub.mutate()} disabled={pub.isPending}>
        {pub.isPending ? <Spinner /> : '등재'}
      </Button>
      {result && <span className="text-success">✓ {result}</span>}
      {err && <span className="text-danger whitespace-pre-line">{err}</span>}
    </div>
  )
}
