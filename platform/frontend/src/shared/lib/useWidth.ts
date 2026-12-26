// 부품이 실제로 차지한 폭 — 그림의 단위를 화면 픽셀에 맞춰, 좁은 화면에서도 그림 안 글자가 줄지 않게 한다
import { useLayoutEffect, useState } from 'react'

/** [붙일 ref, 폭] — 아직 재지 못했으면 `fallback`. */
export function useWidth(fallback: number): [(el: Element | null) => void, number] {
  const [el, ref] = useState<Element | null>(null)
  const [width, setWidth] = useState(fallback)
  useLayoutEffect(() => {
    if (!el || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(([e]) => { if (e.contentRect.width > 0) setWidth(Math.round(e.contentRect.width)) })
    ro.observe(el)
    return () => ro.disconnect()
  }, [el])
  return [ref, width]
}
