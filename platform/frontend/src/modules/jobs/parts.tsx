// 작업 한 건의 조각 — 산출(받기 · 그림 보기 · 모두 받기) · 경고 · 실패 진단 · 로그 창 · 걸린 시간. 세션의 작업 이력과 작업 화면이 함께 쓴다
import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { AlertTriangle, ClipboardCopy, Download, FileText, Image as ImageIcon, LifeBuoy, PackageOpen } from 'lucide-react'
import {
  downloadFile, downloadJobDiagnostics, downloadJobOutputs, getJobDiagnostics, getJobLogs, getJobOutputs, svgBlobUrl,
} from '@/shared/api/endpoints'
import type { Job } from '@/shared/api/types'
import { Button, Spinner } from '@/shared/ui/ui'
import { errorMessage } from '@/shared/api/client'
import { QueryError } from '@/shared/components/QueryError'
import { Modal } from '@/shared/components/Modal'

// 그림마다 **있는 숫자가 다르다** — 한 캡션을 세 그림에 돌려 쓰면 없는 것을 읽으라고 말한다.
//   · 단면: 확대 배율·최소피처가 그림에 있다. 축 선택 근거는 **매니페스트·콘솔**에 있다(그림 아님).
//   · 자유면: **등축**이라 배율이 없다. 자유면 비율·등진 삼각형 수가 요지다.
//   · 층 모식도: 배율도 최소피처도 없다. 바닥 처리한 층과 감싸는 파트가 요지다.
function figAlt(name: string): string {
  if (/_surface\.svg$/i.test(name)) return '자유면 뷰'
  if (/_stackdiagram\.svg$/i.test(name)) return '층 모식도'
  if (/_section\.svg$/i.test(name)) return '단면 그림'
  return '그림'
}

function figCaption(name: string): string {
  if (/_surface\.svg$/i.test(name))
    return '이 뷰는 등축입니다 — 배율이 없고, 얇은 적층은 얇게 보이는 것이 사실입니다. 층 두께는 단면 그림이 답합니다.'
  if (/_stackdiagram\.svg$/i.test(name))
    return '모식도입니다(파트 축 범위로 그립니다) — 바닥 처리한 층은 두께가 과장되므로 옆에 적힌 숫자가 참입니다.'
  if (/_section\.svg$/i.test(name))
    return '그림 안의 확대 배율·최소피처를 함께 읽으십시오 — 축을 고른 근거는 매니페스트(JSON)와 잡 로그에 있습니다.'
  return '그림과 함께 잡 로그의 숫자를 읽으십시오 — 그것이 그림이 거짓말하지 않게 하는 장치입니다.'
}

/** 걸린 시간 — 끝났으면 시작~끝, 도는 중이면 시작~지금(초 · 분 · 시간). 시작 전이면 null. */
export function jobDuration(job: Pick<Job, 'started_at' | 'finished_at'>, now = Date.now()): string | null {
  if (!job.started_at) return null
  const ms = (job.finished_at ? new Date(job.finished_at).getTime() : now) - new Date(job.started_at).getTime()
  if (!Number.isFinite(ms) || ms < 0) return null
  const s = Math.round(ms / 1000)
  if (s < 60) return `${s}초`
  if (s < 3600) return `${Math.floor(s / 60)}분 ${s % 60}초`
  return `${Math.floor(s / 3600)}시간 ${Math.floor((s % 3600) / 60)}분`
}

/** 성공한 잡에도 뜨는 경고 */
export function JobWarnings({ job }: { job: Job }) {
  return (
    <>
      {/* ⚠ status 조건을 걸지 않는다 — **성공한 잡**에 떠야 하는 경고다. rc=0 인데 산출 덱이
          상한 것이 실제 사고의 모양이었다(요소 소실·개행 소실). 실패 자리에 숨기면 못 본다. */}
      {!!job.warnings?.length && (
        <ul className="mt-1 space-y-0.5">
          {job.warnings.map((w, i) => (
            <li key={i} className="flex items-start gap-1.5 text-xs text-warning bg-warning/10 rounded px-2 py-1">
              <AlertTriangle size={12} className="mt-0.5 shrink-0" />
              <span className="break-all">{w}</span>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

/** 산출 — 파일마다 받기 · SVG 는 받기 전에 그림 보기 · 여럿이면 「출력 모두 받기(zip)」. 성공한 잡만 묻는다. */
export function JobOutputs({ job, showEmpty = false }: { job: Job; showEmpty?: boolean }) {
  const sessionId = job.session_id
  // 그림 산출물을 받기 전에 볼 수 있게 — blob URL 은 닫을 때 · 다른 그림으로 바꿀 때 · 화면을 떠날 때 반드시 해제한다(누수).
  const [figUrl, setFigUrl] = useState<string | null>(null)
  const [figName, setFigName] = useState<string>('')
  const figRef = useRef<string | null>(null)
  const putFig = (u: string | null) => { if (figRef.current) URL.revokeObjectURL(figRef.current); figRef.current = u; setFigUrl(u) }
  useEffect(() => () => { if (figRef.current) URL.revokeObjectURL(figRef.current) }, [])
  const outs = useQuery({
    queryKey: ['joboutputs', job.id],
    queryFn: () => getJobOutputs(job.id),
    enabled: job.status === 'succeeded',
  })
  // 내려받기 · 묶음 받기 실패(주소 발급 410 · 409 등 · 받기 자체의 404 · 410 · 429)를 조용히 삼키지 않는다
  const [dlErr, setDlErr] = useState<string | null>(null)
  const linkFailed = (e: unknown) => setDlErr(`내려받지 못했습니다 — ${errorMessage(e)}`)
  const fetchOne = (id: number) => downloadFile(sessionId, id, setDlErr).then(() => setDlErr(null)).catch(linkFailed)
  const fetchAll = useMutation({
    mutationFn: () => downloadJobOutputs(job.id, setDlErr),
    onSuccess: () => setDlErr(null),
    onError: linkFailed,
  })
  return (
    <>
      {showEmpty && outs.isLoading && <Spinner />}
      {showEmpty && outs.data && !outs.data.length && <div className="text-xs text-muted">이 작업은 산출 파일을 남기지 않았습니다(보고만 하는 오퍼레이션 — 결과는 로그에).</div>}
      {outs.isError && <QueryError className="mt-1" error={outs.error} onRetry={() => outs.refetch()} what="산출 파일 목록을 불러오지 못했습니다" />}
      {job.status === 'succeeded' && !!outs.data?.length && (
        <div className="flex flex-wrap gap-1 mt-1">
          {outs.data.map((f) => (
            <span key={f.id} className="inline-flex items-center gap-1">
              <button onClick={() => fetchOne(f.id)} title={`${f.filename} 내려받기`}
                className="inline-flex items-center gap-1 text-xs rounded bg-success/15 text-success px-2 py-0.5 hover:opacity-80">
                <Download size={11} aria-hidden /> {f.filename}
              </button>
              {/* 그림 산출물은 받기 전에 **볼 수** 있어야 한다 — 지금까지 프런트에 서버가 구운
                  그림을 띄울 자리가 아예 없었다(`<img` 태그 0건). */}
              {/\.svg$/i.test(f.filename) && (
                <button onClick={() => svgBlobUrl(sessionId, f.id).then((u) => { setFigName(f.filename); putFig(u) }).catch((e) => setDlErr(errorMessage(e)))}
                  className="inline-flex items-center gap-1 text-xs rounded bg-primary/15 text-primary px-2 py-0.5 hover:opacity-80">
                  <ImageIcon size={11} /> 그림 보기
                </button>
              )}
            </span>
          ))}
          {/* 산출이 여럿이면 하나씩 누르지 않게 — 서버가 zip 으로 묶어 흘려 보낸다 */}
          {outs.data.length > 1 && (
            <button onClick={() => fetchAll.mutate()} disabled={fetchAll.isPending}
              className="inline-flex items-center gap-1 text-xs rounded border border-success/40 text-success px-2 py-0.5 hover:bg-success/10 disabled:opacity-50">
              {fetchAll.isPending ? <Spinner /> : <PackageOpen size={11} aria-hidden />} 출력 모두 받기(zip)
            </button>
          )}
        </div>
      )}
      {dlErr && <div role="alert" className="text-xs text-danger mt-1 whitespace-pre-line">{dlErr}</div>}
      {figUrl && (
        <div className="mt-2">
          {/* ⚠ `<img>` 로만 띄운다 — SVG 안 스크립트가 실행되지 않는 유일한 경로다.
              `dangerouslySetInnerHTML`·`<object>`·`<iframe>` 으로 바꾸면 저장형 XSS 가 된다. */}
          <img src={figUrl} alt={figAlt(figName)} className="max-w-full border border-border rounded bg-white" />
          <div className="mt-1 flex items-center gap-2">
            <button onClick={() => putFig(null)}
              className="text-xs text-muted hover:underline">닫기</button>
            <span className="text-[11px] text-muted">{figCaption(figName)}</span>
          </div>
        </div>
      )}
    </>
  )
}

/** 실패한 잡의 진단 정보를 넘기는 자리 — 짧은 요약은 클립보드, 전문은 .zip 이다.
 *
 *  ⚠ **덱 본문은 사용자가 켤 때만** 담는다. 고객 CAE 모델이라 형상·물성이 IP 다.
 *  ⚠ 클립보드는 거부될 수 있다(권한·비보안 컨텍스트). 그때 조용히 실패하면 사용자는 복사된 줄
 *     알고 빈 것을 붙인다 — 그래서 선택 가능한 텍스트로 되돌아간다. */
export function DiagnosticsActions({ jobId }: { jobId: string }) {
  const [deckLines, setDeckLines] = useState(false)
  const [copied, setCopied] = useState(false)
  const [fallback, setFallback] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const copy = useMutation({
    mutationFn: () => getJobDiagnostics(jobId, deckLines),
    onSuccess: async ({ summary }) => {
      setErr(null)
      try {
        await navigator.clipboard.writeText(summary)
        setCopied(true)
        setTimeout(() => setCopied(false), 2000)
      } catch {
        setFallback(summary)
      }
    },
    onError: (e) => setErr(errorMessage(e)),
  })
  const save = useMutation({
    mutationFn: () => downloadJobDiagnostics(jobId, deckLines),
    onError: (e) => setErr(errorMessage(e)),
  })

  return (
    <div className="mt-1.5 rounded bg-bg px-2 py-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1 text-xs text-muted"><LifeBuoy size={12} /> 진단</span>
        <Button size="sm" variant="ghost" disabled={copy.isPending} onClick={() => copy.mutate()}>
          <ClipboardCopy size={13} /> {copied ? '복사됨' : '정보 복사'}
        </Button>
        <Button size="sm" variant="ghost" disabled={save.isPending} onClick={() => save.mutate()}>
          <Download size={13} /> 파일 받기
        </Button>
        <label className="inline-flex items-center gap-1 text-xs text-muted cursor-pointer">
          <input type="checkbox" checked={deckLines} onChange={(e) => setDeckLines(e.target.checked)} />
          덱 발췌 더 담기
        </label>
      </div>
      {/* ⚠ 약속을 정확히 적는다. 처음엔 "덱의 문제 줄 포함" 이라고 써서 **끄면 덱 본문이 안
          나간다**는 뜻으로 읽혔는데 그것이 거짓이었다 — 도구가 참조 문제를 보고할 때 덱 원문
          줄을 stdout 에 그대로 찍고, 로그 꼬리는 이 체크박스와 무관하게 실린다. */}
      <div className="text-[11px] text-muted mt-1">
        로그에는 도구가 출력한 덱 줄이 이미 포함될 수 있습니다. 이 항목은 <b>그 밖의 발췌</b>를 더할지만 정합니다.
      </div>
      {err && <div className="text-xs text-danger mt-1 whitespace-pre-line">진단 정보를 가져오지 못했습니다: {err}</div>}
      {fallback && (
        <div className="mt-1">
          <div className="text-xs text-muted mb-1">클립보드를 쓸 수 없습니다 — 아래 내용을 직접 복사하십시오.</div>
          <textarea readOnly value={fallback} onFocus={(e) => e.currentTarget.select()}
            className="mono w-full h-40 text-xs bg-surface border border-border rounded p-2" />
        </div>
      )}
    </div>
  )
}

export function LogModal({ jobId, onClose }: { jobId: string; onClose: () => void }) {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ['joblogs', jobId], queryFn: () => getJobLogs(jobId) })
  return (
    <Modal open onClose={onClose} className="max-w-3xl" titleClassName="text-sm font-medium"
           title={<><FileText size={14} aria-hidden /> 로그 — <span className="mono truncate">{jobId}</span></>}>
      {isLoading ? <Spinner />
        : error ? <QueryError error={error} onRetry={() => refetch()} what="로그를 불러오지 못했습니다" />
        : <pre className="mono text-xs whitespace-pre-wrap">{data || '(로그 없음)'}</pre>}
    </Modal>
  )
}
