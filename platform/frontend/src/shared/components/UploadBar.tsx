// 올리기 진행 막대 — 보낸 양 · 비율 · 멈추기(큰 덱 · 리포트를 올리는 동안 멈춘 화면처럼 보이지 않게)
import type { UploadProgress } from '@/shared/api/endpoints'
import { fmtBytes } from '@/shared/lib/cn'

export function UploadBar({ progress, label = '올리는 중', onCancel }: {
  progress: UploadProgress | null
  label?: string
  onCancel?: () => void
}) {
  const pct = progress?.total ? Math.min(100, Math.round((progress.loaded / progress.total) * 100)) : null
  // 다 보냈는데 응답이 아직이면 서버가 받은 것을 검사하는 중이다(큰 덱은 info · 인클루드 검사가 돈다)
  const waiting = pct === 100
  return (
    <div className="px-3 py-2 border-b border-border text-xs space-y-1" role="status" aria-live="polite">
      <div className="flex items-center gap-2">
        <span className="text-muted">
          {waiting ? '다 보냈습니다 — 서버가 받은 파일을 검사하는 중…' : `${label}…`}
          {progress && !waiting && (
            <> {fmtBytes(progress.loaded)}{progress.total ? ` / ${fmtBytes(progress.total)}` : ''}{pct != null ? ` (${pct}%)` : ''}</>
          )}
        </span>
        <span className="flex-1" />
        {onCancel && !waiting && (
          <button type="button" onClick={onCancel} className="rounded border border-border px-1.5 py-0.5 text-muted hover:text-danger">
            멈추기
          </button>
        )}
      </div>
      <div className="h-1.5 rounded-full bg-bg overflow-hidden" aria-hidden>
        <div className={waiting ? 'h-full bg-primary animate-pulse' : 'h-full bg-primary transition-all duration-300'}
             style={{ width: `${pct ?? 5}%` }} />
      </div>
    </div>
  )
}
