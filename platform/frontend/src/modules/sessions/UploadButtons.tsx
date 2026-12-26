// 올리기 단추 둘(파일 · 폴더)과 끌어 놓는 자리 — 폴더는 하위 경로를 살려야 *INCLUDE 가 이어진다
import { useRef, useState, type DragEvent, type ReactNode } from 'react'
import { FolderUp, Upload as UploadIcon } from 'lucide-react'
import { Button, Spinner } from '@/shared/ui/ui'
import { UploadBar } from '@/shared/components/UploadBar'
import { cn } from '@/shared/lib/cn'
import type { Upload } from './useUpload'

export function UploadButtons({ upload, size = 'sm' }: { upload: Upload; size?: 'sm' | 'md' }) {
  const file = useRef<HTMLInputElement>(null)
  const dir = useRef<HTMLInputElement>(null)
  const pick = (e: React.ChangeEvent<HTMLInputElement>) => { upload.start(Array.from(e.target.files ?? [])); e.target.value = '' }
  return (
    <div className="flex items-center gap-1.5">
      <input ref={file} type="file" multiple hidden onChange={pick} />
      {/* webkitdirectory 는 표준 속성이 아니라 React 타입에 없어 확장 속성으로 넘긴다 */}
      <input ref={dir} type="file" multiple hidden onChange={pick} {...({ webkitdirectory: '', directory: '' } as Record<string, string>)} />
      <Button size={size} variant={size === 'sm' ? 'ghost' : 'outline'} onClick={() => dir.current?.click()} disabled={upload.pending}
              title="폴더째 올립니다 — *INCLUDE 가 하위 폴더를 가리키면 이쪽을 쓰십시오">
        <FolderUp size={14} aria-hidden /> 폴더
      </Button>
      <Button size={size} variant="primary" onClick={() => file.current?.click()} disabled={upload.pending}>
        {upload.pending ? <Spinner /> : <UploadIcon size={14} aria-hidden />} 업로드
      </Button>
    </div>
  )
}

/** 파일을 끌어 놓는 자리 — 안에 든 것을 감싸고, 끌고 들어오면 테두리로 알린다. */
export function DropArea({ upload, className, children }: { upload: Upload; className?: string; children: ReactNode }) {
  const [over, setOver] = useState(false)
  const drop = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    if (upload.pending) return
    // 끌어 놓은 폴더는 하위 경로가 실리지 않는다 — 올리면 *INCLUDE 가 끊기므로 단추로 보낸다
    if (Array.from(e.dataTransfer.items).some((i) => i.webkitGetAsEntry?.()?.isDirectory)) { upload.setError('폴더는 끌어 놓지 말고 「폴더」 단추로 올리십시오. 그래야 하위 폴더의 경로가 그대로 남습니다.'); return }
    upload.start(Array.from(e.dataTransfer.files))
  }
  return (
    <div onDragOver={(e) => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); setOver(true) } }} onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(false) }} onDrop={drop}
         className={cn(className, over && 'outline-dashed outline-2 -outline-offset-4 outline-primary')}>
      {children}
      {upload.pending && <UploadBar progress={upload.progress} label="파일을 올리는 중" onCancel={upload.cancel} />}
      {upload.error && <div role="alert" className="whitespace-pre-line px-3 py-2 text-xs text-danger">{upload.error}</div>}
    </div>
  )
}
