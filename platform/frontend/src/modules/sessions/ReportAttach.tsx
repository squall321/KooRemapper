// 리포트에 묶음 붙이기 — StepForge CAD 묶음(attach_cad) · SceneForge 렌더 결과(attach_render)를 브라우저 zip 또는 세션의 zip 파일로. 리포트 주인에게만 그린다
import { useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Box, Clapperboard, Paperclip } from 'lucide-react'
import { attachReportCad, attachReportRender, type AttachSource, type UploadProgress } from '@/shared/api/endpoints'
import type { ReportCad, SessionFile } from '@/shared/api/types'
import { errorMessage } from '@/shared/api/client'
import { Button, Select, Spinner } from '@/shared/ui/ui'
import { UploadBar } from '@/shared/components/UploadBar'
import { ConfirmDialog } from '@/shared/components/ConfirmDialog'
import { fmtDate } from '@/shared/lib/cn'

type Kind = 'cad' | 'render'
const WHAT: Record<Kind, { title: string; hint: string; icon: typeof Box }> = {
  cad: { title: 'CAD 묶음 붙이기', icon: Box,
         hint: 'StepForge fe_cad 묶음(manifest.json · glb · weights · parts · pairs 를 담은 zip)을 리포트의 기기 형상으로 붙입니다 — 구면 위험도 맵의 「형상 보기」 가 씁니다. 리포트 하나에 묶음 하나이고 다른 열쇠면 갈아 끼웁니다.' },
  render: { title: '렌더 결과 붙이기', icon: Clapperboard,
            hint: 'SceneForge 렌더 결과(render_result.json + mp4 · 정지 화면을 담은 zip)를 리포트 미디어로 더합니다 — 있던 미디어는 그대로이고 같은 render_id 는 바꾸지 않습니다.' },
}

// cad — 이 리포트에 이미 붙은 CAD 묶음(없으면 null). 있으면 갈아 끼우기 전에 확인 창을 띄운다(서버가 옛 묶음 파일을 지운다)
export function ReportAttach({ reportId, files, cad = null }: { reportId: string; files: SessionFile[]; cad?: ReportCad | null }) {
  const [open, setOpen] = useState<Kind | null>(null)
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        {(Object.keys(WHAT) as Kind[]).map((k) => {
          const Icon = WHAT[k].icon
          return (
            <Button key={k} size="sm" variant="ghost" onClick={() => setOpen(open === k ? null : k)} aria-expanded={open === k}>
              <Icon size={13} aria-hidden /> {WHAT[k].title}
            </Button>
          )
        })}
      </div>
      {open && <AttachForm key={open} kind={open} reportId={reportId} files={files} cad={cad} />}
    </div>
  )
}

function AttachForm({ kind, reportId, files, cad }: { kind: Kind; reportId: string; files: SessionFile[]; cad: ReportCad | null }) {
  const qc = useQueryClient()
  const inputRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [fileId, setFileId] = useState('')
  const [prog, setProg] = useState<UploadProgress | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [warn, setWarn] = useState<string[]>([])
  const [err, setErr] = useState<string | null>(null)
  const [asking, setAsking] = useState(false)
  const zips = files.filter((f) => /\.zip$/i.test(f.filename))
  // 이미 붙은 CAD 묶음이 있으면 묻는다 — 다른 열쇠면 갈아 끼우고 서버가 옛 묶음 파일을 지운다(되돌릴 수 없다 · 사용자 결정 12-04)
  const replacing = kind === 'cad' && !!cad
  const go = useMutation({
    mutationFn: async () => {
      const src: AttachSource = file ? { file } : { fileId: Number(fileId) }
      const ac = new AbortController()
      abortRef.current = ac
      setProg({ loaded: 0, total: file?.size ?? null })
      const opts = { onProgress: setProg, signal: ac.signal }
      if (kind === 'cad') {
        const r = await attachReportCad(reportId, src, opts)
        return { text: r.already ? '이미 붙은 묶음입니다 — 바꾼 것이 없습니다.'
          : `CAD 묶음을 ${r.replaced ? '갈아 끼웠습니다' : '붙였습니다'} — 파트 ${r.n_parts} · 파일 ${r.stored}개.`, warnings: r.warnings ?? [] }
      }
      const r = await attachReportRender(reportId, src, opts)
      return { text: r.already ? '이미 받은 렌더입니다 — 바꾼 것이 없습니다.'
        : r.ok ? `렌더 결과를 붙였습니다 — 파일 ${r.stored}개 · 리포트 미디어 ${r.media_total}개.` : '실패한 렌더를 기록했습니다(붙인 그림은 없습니다).', warnings: r.warnings ?? [] }
    },
    onSuccess: (r) => {
      setErr(null); setMsg(r.text); setWarn(r.warnings); setFile(null); setFileId('')
      qc.invalidateQueries({ queryKey: ['report', reportId] })
    },
    onError: (e) => { setMsg(null); setWarn([]); setErr(axios.isCancel(e) ? '올리기를 멈췄습니다.' : errorMessage(e)) },
    onSettled: () => { setProg(null); abortRef.current = null },
  })
  const w = WHAT[kind]
  return (
    <div className="rounded border border-border p-3 space-y-2" role="group" aria-label={w.title}>
      <p className="text-muted">{w.hint} 리포트 주인만 붙입니다 — 받는 쪽 검사에 하나라도 걸리면 통째로 거절합니다(아무것도 저장하지 않습니다).</p>
      <div className="flex flex-wrap items-center gap-2">
        <input ref={inputRef} type="file" accept=".zip" hidden aria-label={`${w.title} — zip 파일`}
               onChange={(e) => { setFile(e.target.files?.[0] ?? null); setFileId(''); e.target.value = '' }} />
        <Button size="sm" variant="outline" onClick={() => inputRef.current?.click()}><Paperclip size={13} aria-hidden /> zip 고르기</Button>
        <span className="text-muted">{file ? file.name : '또는'}</span>
        {!file && (
          <Select className="h-8 w-64 text-xs" value={fileId} onChange={(e) => setFileId(e.target.value)} aria-label="세션의 zip 파일">
            <option value="">{zips.length ? '세션에 올린 zip 파일…' : '세션에 zip 파일이 없습니다'}</option>
            {zips.map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
          </Select>
        )}
        <Button size="sm" variant="primary" disabled={(!file && !fileId) || go.isPending} onClick={() => (replacing ? setAsking(true) : go.mutate())}>
          {go.isPending ? <Spinner /> : '붙이기'}
        </Button>
      </div>
      {replacing && <div className="text-muted">이미 붙은 묶음 — 열쇠 <span className="mono">{cad!.key.slice(0, 12)}</span> · 붙인 때 {fmtDate(cad!.attached_at)} · 파일 {cad!.files?.length ?? 0}개.</div>}
      {prog && <UploadBar progress={prog} label="묶음을 올리는 중" onCancel={() => abortRef.current?.abort()} />}
      {msg && <div role="status" className="text-success">{msg}</div>}
      {warn.length > 0 && <ul className="text-warning list-disc pl-4">{warn.map((x, i) => <li key={i}>{x}</li>)}</ul>}
      {err && <div role="alert" className="text-danger whitespace-pre-wrap">{err}</div>}
      <ConfirmDialog open={asking} danger title="CAD 묶음 갈아 끼우기" confirmLabel="갈아 끼우기"
                     message={`이 리포트에는 CAD 묶음(열쇠 ${cad?.key.slice(0, 12) ?? ''} · 파일 ${cad?.files?.length ?? 0}개)이 이미 붙어 있습니다. 다른 묶음이면 갈아 끼우고, 서버가 옛 묶음 파일(세션의 cad/${reportId}/ 아래)을 지웁니다 — 되돌릴 수 없습니다. 같은 묶음이면 아무것도 바꾸지 않습니다. 계속하시겠습니까?`}
                     onConfirm={() => { setAsking(false); go.mutate() }} onCancel={() => setAsking(false)} />
    </div>
  )
}
