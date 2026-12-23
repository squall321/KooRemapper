// 솔버 내보내기(export_solver) 작업의 보고 — 키워드마다 그대로 · 근사 · 못 옮김 · 뜻 없음의 수와 까닭을 표로. 작업 이력과 작업 화면이 함께 쓴다
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { TableProperties } from 'lucide-react'
import { getJobOutputs } from '@/shared/api/endpoints'
import type { Job } from '@/shared/api/types'
import { Button, Spinner } from '@/shared/ui/ui'
import { QueryError } from '@/shared/components/QueryError'
import { getExportReport, type ExportReport } from './api'

type Klass = 'exact' | 'approx' | 'dropped' | 'ignored'
// 볼 것부터 — 못 옮김 · 근사가 앞이다
const CLASSES: [Klass, string, string][] = [
  ['dropped', '못 옮김', 'text-danger'], ['approx', '근사', 'text-warning'], ['exact', '그대로', ''], ['ignored', '뜻 없음', 'text-muted'],
]

async function load(job: Job): Promise<ExportReport> {
  const outs = await getJobOutputs(job.id)
  const file = outs.find((f) => f.filename === job.args.report) ?? outs.find((f) => f.filename.endsWith('_export.json'))
  if (!file) throw new Error('이 작업의 산출에 내보내기 보고가 없습니다.')
  return getExportReport(job.session_id, file.id)
}

/** 보고 보기 단추와 표 — export_solver 가 아니면 아무것도 그리지 않는다. strict 로 실패한 작업도 보고는 남아 함께 연다. */
export function ExportReportView({ job }: { job: Job }) {
  const [open, setOpen] = useState(false)
  const applies = job.operation === 'export_solver' && !!job.output_file_ids?.length
  const q = useQuery({ queryKey: ['exportreport', job.id], queryFn: () => load(job), enabled: applies && open, staleTime: Infinity })
  if (!applies) return null
  const r = q.data
  const s = r?.summary
  const rows = [...(r?.keywords ?? [])].sort((a, b) => b.dropped - a.dropped || b.approx - a.approx)
  return (
    <div className="mt-1.5">
      <Button size="sm" onClick={() => setOpen(!open)} aria-expanded={open}>
        <TableProperties size={13} aria-hidden /> 내보내기 보고 {open ? '접기' : '보기'}
      </Button>
      {open && q.isLoading && <Spinner className="ml-2" />}
      {open && q.isError && <QueryError className="mt-1" error={q.error} onRetry={() => q.refetch()} what="내보내기 보고를 불러오지 못했습니다" />}
      {open && r && (
        <div className="mt-1.5 space-y-1">
          <div className="text-xs text-muted">
            {r.target}{s && ` · 카드 묶음 ${s.blocks}개 — ${CLASSES.map(([k, l]) => `${l} ${s[k]}`).join(' · ')}`}
            {!r.output_written && ' · 변환 파일은 쓰지 않았습니다'}
          </div>
          {r.error && <div className="text-xs text-danger whitespace-pre-line">{r.error}</div>}
          {r.output_written && r.loads_file && (
            <div className="text-xs">
              <span className="mono break-all">{r.loads_file}</span> — 시간 하중 · 초기 속도 · 해석 설정입니다. MAPDL 에서는 .cdb 다음에 읽고, ANSYS Mechanical 에서는 해석 환경의 명령(Commands) 개체에 넣으십시오.
            </div>
          )}
          {r.output_written && !!r.target_detail?.mechanical?.not_imported.length && (
            <details className="text-xs">
              <summary className="cursor-pointer text-warning">ANSYS Mechanical 로는 오지 않는 것 {r.target_detail.mechanical.not_imported.length}가지</summary>
              <ul className="mt-0.5 space-y-0.5 text-muted">
                {r.target_detail.mechanical.not_imported.map((x) => <li key={x.what}><span className="mono">{x.what}</span> {x.count} — {x.why}</li>)}
              </ul>
            </details>
          )}
          {r.keywords && <div className="max-h-72 overflow-auto rounded border border-border">
            <table className="w-full text-xs" aria-label="내보내기 보고 표">
              <thead className="text-muted">
                <tr className="text-left">
                  <th className="px-2 py-1">키워드 · 까닭</th>
                  {CLASSES.map(([k, l]) => <th key={k} className="px-2 py-1 text-right whitespace-nowrap">{l}</th>)}
                </tr>
              </thead>
              <tbody>
                {rows.map((k) => (
                  <tr key={k.keyword} className="border-t border-border align-top">
                    <td className="px-2 py-1">
                      <div className="mono break-all">{k.keyword}</div>
                      {k.why.length > 0 && <div className="text-muted">{k.why.join(' · ')}</div>}
                    </td>
                    {CLASSES.map(([c, , tone]) => (
                      <td key={c} className={`px-2 py-1 text-right tabular-nums ${k[c] ? tone : 'text-muted/50'}`}>{k[c]}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>}
        </div>
      )}
    </div>
  )
}
