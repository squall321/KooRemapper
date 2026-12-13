// 불러오기 실패 상자 — 빈 결과와 실패를 가른다(서버 message · errors[] · 진단 번호 · 다시 시도)
import { AlertTriangle, RotateCw } from 'lucide-react'
import { errorInfo } from '@/shared/api/client'
import { cn } from '@/shared/lib/cn'

export function QueryError({ error, onRetry, what = '불러오지 못했습니다', className }: {
  error: unknown
  onRetry?: () => void
  /** 무엇을 못 했나 — 「리포트를 불러오지 못했습니다」 처럼 */
  what?: string
  className?: string
}) {
  const i = errorInfo(error)
  return (
    <div role="alert" className={cn('rounded-md border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger', className)}>
      <div className="flex items-start gap-2">
        <AlertTriangle size={14} className="shrink-0 mt-0.5" aria-hidden />
        <div className="min-w-0 flex-1 space-y-0.5">
          <div className="font-medium">{what}{i.status ? ` (${i.status})` : ''}</div>
          <div className="whitespace-pre-wrap break-words">{i.message}</div>
          {i.details.length > 0 && (
            <ul className="list-disc pl-4">
              {i.details.slice(0, 20).map((d, k) => <li key={k} className="break-words">{d}</li>)}
            </ul>
          )}
          {i.requestId && <div className="text-muted">진단 번호 <span className="mono">{i.requestId}</span></div>}
        </div>
        {onRetry && (
          <button onClick={onRetry} className="shrink-0 inline-flex items-center gap-1 rounded border border-danger/40 px-1.5 py-0.5 hover:bg-danger/10">
            <RotateCw size={12} aria-hidden /> 다시 시도
          </button>
        )}
      </div>
    </div>
  )
}
