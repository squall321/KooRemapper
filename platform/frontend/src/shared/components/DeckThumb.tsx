// 덱의 작은 그림 — 서버가 겉면으로 그린 PNG 를 보이는 자리에 들어올 때만 받는다. 그릴 수 없으면 상자 그림으로 대신한다
import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Box } from 'lucide-react'
import { deckThumbnail } from '@/shared/api/endpoints'
import { BlobImg } from './BlobImg'
import { cn } from '@/shared/lib/cn'

// 한 번에 둘까지만 받는다 — 처음 그리는 그림은 몇 초씩 걸리고 브라우저가 한 서버에 여는 연결은 여섯이라, 그림이 다 잡으면 누른 화면이 그동안 열리지 않는다
const AT_ONCE = 2
let taken = 0
const line: (() => void)[] = []
export async function inTurn<T>(signal: AbortSignal, get: () => Promise<T>): Promise<T> {
  while (taken >= AT_ONCE) await new Promise<void>((go) => line.push(go))
  taken++
  try {
    signal.throwIfAborted()                    // 기다리는 사이 화면을 떠났으면 받지 않고 다음 차례로
    return await get()
  } finally {
    taken--
    line.shift()?.()
  }
}

export function DeckThumb({ sessionId, fileId, className, alt = '' }: { sessionId: string; fileId: number | null | undefined; className?: string; alt?: string }) {
  const box = useRef<HTMLSpanElement>(null)
  const [near, setNear] = useState(typeof IntersectionObserver === 'undefined')
  useEffect(() => {
    if (near || !box.current) return
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) setNear(true) }, { rootMargin: '120px' })
    io.observe(box.current)
    return () => io.disconnect()
  }, [near])
  const q = useQuery({
    // 열쇠가 세션으로 시작한다 — 파일을 올리거나 지우거나 작업이 끝나 세션을 다시 읽으면 그림도 다시 묻는다(그대로면 304)
    queryKey: ['session', sessionId, 'thumb', fileId], queryFn: ({ signal }) => inTurn(signal, () => deckThumbnail(sessionId, fileId!, signal)),
    enabled: near && !!fileId, staleTime: 30_000, gcTime: 30 * 60_000, retry: false,
  })
  return (
    <span ref={box} className={cn('relative grid shrink-0 place-items-center overflow-hidden rounded-lg border border-border bg-bg', className)}>
      {q.data && !q.isError ? <BlobImg blob={q.data} alt={alt} className="h-full w-full object-contain p-[4%]" />
        : <Box className={cn('h-1/3 w-1/3 text-muted/50', q.isFetching && 'animate-pulse')} aria-hidden />}
    </span>
  )
}
