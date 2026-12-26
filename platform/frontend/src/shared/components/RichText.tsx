// 카탈로그의 긴 설명을 읽을 수 있게 — `**굵게**` 와 `` `코드` `` 만 그리고 줄바꿈은 그대로 둔다(HTML 은 해석하지 않는다)
import { Fragment } from 'react'
import { cn } from '@/shared/lib/cn'

const MARK = /(\*\*[^*\n]+\*\*|`[^`\n]+`)/g

export function RichText({ text, className }: { text: string; className?: string }) {
  return (
    <div className={cn('whitespace-pre-line break-words', className)}>
      {text.split(MARK).map((s, i) => (i % 2 === 0 ? <Fragment key={i}>{s}</Fragment>
        : s.startsWith('**') ? <strong key={i} className="font-semibold text-fg">{s.slice(2, -2)}</strong>
        : <code key={i} className="mono text-fg">{s.slice(1, -1)}</code>))}
    </div>
  )
}
