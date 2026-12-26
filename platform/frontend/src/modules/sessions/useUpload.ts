// 세션에 파일 올리기 — 진행 · 멈추기 · 실패 글을 한 벌로(파일 칸과 빈 세션의 끌어 놓기 자리가 함께 쓴다)
import { useRef, useState } from 'react'
import axios from 'axios'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { uploadFiles, type UploadProgress } from '@/shared/api/endpoints'
import { errorMessage } from '@/shared/api/client'

export function useUpload(sessionId: string) {
  const qc = useQueryClient()
  const [progress, setProgress] = useState<UploadProgress | null>(null)
  const [error, setError] = useState<string | null>(null)
  const abort = useRef<AbortController | null>(null)
  const run = useMutation({
    mutationFn: (files: File[]) => {
      const ac = new AbortController()
      abort.current = ac
      setProgress({ loaded: 0, total: files.reduce((n, f) => n + f.size, 0) || null })
      return uploadFiles(sessionId, files, { onProgress: setProgress, signal: ac.signal })
    },
    // 세션 열쇠 아래의 인클루드 검사 · 덱 요지까지 함께 새로 묻는다
    onSuccess: () => { setError(null); qc.invalidateQueries({ queryKey: ['session', sessionId] }); qc.invalidateQueries({ queryKey: ['sessions'] }) },
    onError: (e) => setError(axios.isCancel(e) ? '올리기를 멈췄습니다.' : errorMessage(e)),
    onSettled: () => { setProgress(null); abort.current = null },
  })
  return { start: (files: File[]) => { if (files.length) run.mutate(files) }, pending: run.isPending, progress, error, setError, cancel: () => abort.current?.abort() }
}
export type Upload = ReturnType<typeof useUpload>
