// 브라우저 탭 제목 — 화면 이름과 알림 배지 수를 한 곳에서 합쳐 document.title 에 쓴다
import { useEffect } from 'react'

export const PRODUCT = 'DynaForge'

let page = ''
let badge = 0

function apply() {
  const base = page ? `${page} · ${PRODUCT}` : PRODUCT
  document.title = badge > 0 ? `(${badge}) ${base}` : base
}

/** 화면 이름을 탭 제목에 — 화면이 바뀌면 다음 화면이 덮어쓴다. 비우면 제품 이름만. */
export function setPageTitle(title: string) {
  page = title
  apply()
}

/** 읽지 않은 알림 수 — 0 이면 배지를 뗀다. */
export function setTitleBadge(n: number) {
  badge = Math.max(0, n)
  apply()
}

export function usePageTitle(title: string | null | undefined) {
  useEffect(() => {
    if (title != null) setPageTitle(title)
  }, [title])
}
