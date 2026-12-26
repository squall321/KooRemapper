// 덱의 작은 그림 — 서버가 겉면으로 그린 PNG 를 보이는 자리에 들어올 때만 받는다. 그릴 수 없으면 상자 그림으로 대신한다
import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Box } from 'lucide-react'
import { deckThumbnail } from '@/shared/api/endpoints'
import { BlobImg } from './BlobImg'
import { cn } from '@/shared/lib/cn'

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
    queryKey: ['deck-thumb', sessionId, fileId], queryFn: () => deckThumbnail(sessionId, fileId!),
    enabled: near && !!fileId, staleTime: Infinity, gcTime: 30 * 60_000, retry: false,
  })
  return (
    <span ref={box} className={cn('relative grid shrink-0 place-items-center overflow-hidden rounded-lg border border-border bg-bg', className)}>
      {q.data ? <BlobImg blob={q.data} alt={alt} className="h-full w-full object-contain p-[4%]" />
        : <Box className={cn('h-1/3 w-1/3 text-muted/50', q.isFetching && 'animate-pulse')} aria-hidden />}
    </span>
  )
}
