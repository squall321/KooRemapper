// 접근 가능한 대화창 틀 — role=dialog · aria-modal · 제목 잇기 · Escape 로 닫기 · Tab 이 창 안에서 돈다 · 닫으면 연 단추로 초점을 돌려준다
import { useEffect, useId, useRef } from 'react'
import type { ReactNode } from 'react'
import { X } from 'lucide-react'
import { cn } from '@/shared/lib/cn'

const FOCUSABLE = 'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'

export function Modal({ open, onClose, title, children, className, titleClassName, bodyClassName, initialFocus }: {
  open: boolean
  onClose: () => void
  /** 머리 제목 — aria-labelledby 로 창 이름이 된다 */
  title: ReactNode
  children: ReactNode
  className?: string
  titleClassName?: string
  bodyClassName?: string
  /** 처음 초점을 둘 요소의 선택자(없으면 창 안 첫 요소 — 닫기 단추 다음의 첫 칸이 아니라 차례상 첫 요소) */
  initialFocus?: string
}) {
  const box = useRef<HTMLDivElement>(null)
  const titleId = useId()
  const closeRef = useRef(onClose)
  closeRef.current = onClose

  useEffect(() => {
    if (!open) return
    const opener = document.activeElement as HTMLElement | null
    const el = box.current
    const first = (initialFocus && el?.querySelector<HTMLElement>(initialFocus)) || el?.querySelector<HTMLElement>(FOCUSABLE) || el
    first?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { e.stopPropagation(); closeRef.current(); return }
      if (e.key !== 'Tab' || !el) return
      const items = Array.from(el.querySelectorAll<HTMLElement>(FOCUSABLE)).filter((n) => n.offsetParent !== null)
      if (!items.length) { e.preventDefault(); el.focus(); return }
      const a = items[0], z = items[items.length - 1]
      // 초점이 창 밖으로 빠졌으면(누른 단추가 꺼지거나 내용이 바뀌어 body 로) 창 안으로 되돌린다
      if (!el.contains(document.activeElement)) { e.preventDefault(); (e.shiftKey ? z : a).focus(); return }
      if (e.shiftKey && (document.activeElement === a || document.activeElement === el)) { e.preventDefault(); z.focus() }
      else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus() }
    }
    document.addEventListener('keydown', onKey, true)
    return () => {
      document.removeEventListener('keydown', onKey, true)
      // 연 단추가 아직 화면에 있으면 그리로 초점을 돌려준다
      if (opener && document.contains(opener)) opener.focus()
    }
  }, [open, initialFocus])

  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-4" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div
        ref={box}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className={cn('w-full max-w-md max-h-[85vh] flex flex-col overflow-hidden rounded-lg border border-border bg-surface shadow-xl outline-none', className)}
      >
        <div className="flex items-center gap-2 px-4 py-3 border-b border-border">
          <h2 id={titleId} className={cn('flex-1 min-w-0 text-base font-semibold text-fg flex items-center gap-2', titleClassName)}>{title}</h2>
          <button type="button" onClick={onClose} aria-label="닫기" className="rounded p-1 text-muted hover:text-fg hover:bg-bg">
            <X size={16} aria-hidden />
          </button>
        </div>
        <div className={cn('p-4 overflow-auto', bodyClassName)}>{children}</div>
      </div>
    </div>
  )
}
