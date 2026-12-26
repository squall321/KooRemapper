// 오퍼레이션의 이름 — 무엇을 하는지를 한글로 먼저, 명령 이름은 뒤에 작게
import { cn } from '@/shared/lib/cn'
import { opTitle } from '@/shared/lib/operations'

export function OpName({ op, summary, className }: { op: string; summary?: string; className?: string }) {
  const title = opTitle(op, summary)
  return <span className={cn('min-w-0', className)}>{title}{title !== op && <> <code className="text-xs font-normal text-muted">{op}</code></>}</span>
}
