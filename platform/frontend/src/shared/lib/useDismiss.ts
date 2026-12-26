// 펼친 메뉴 · 창을 밖을 누르거나 Escape 로 닫는다 — Escape 로 닫으면 초점을 연 단추로 돌려준다
import { useEffect, type RefObject } from 'react'

export function useDismiss(box: RefObject<HTMLElement | null>, open: boolean, close: () => void) {
  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) close() }
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      close()
      box.current?.querySelector<HTMLElement>('[aria-expanded]')?.focus()
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDown); document.removeEventListener('keydown', onKey) }
  }, [open]) // eslint-disable-line react-hooks/exhaustive-deps
}
