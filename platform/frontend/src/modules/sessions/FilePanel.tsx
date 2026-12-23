import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Upload, Download, Trash2, ChevronRight, FileText, FolderUp, AlertTriangle, CopyPlus, Box } from 'lucide-react'
import { deleteFile, downloadFile, getIncludeStatus, uploadFiles } from '@/shared/api/endpoints'
import type { SessionFile } from '@/shared/api/types'
import type { RefDangling } from '@/shared/api/endpoints'
import { Button, Card, CardBody, CardHeader, EmptyState, Spinner } from '@/shared/ui/ui'
import { fmtBytes } from '@/shared/lib/cn'
import { errorMessage } from '@/shared/api/client'
import { ConfirmDialog } from '@/shared/components/ConfirmDialog'
import { ConnectivityView } from './ConnectivityView'
import { ImportPicker } from './sharing'
import { TableAddress, hasTables } from './TableAddress'
import { QueryError } from '@/shared/components/QueryError'
import { FileKindBadge } from '@/shared/components/Labels'
import axios from 'axios'
import type { UploadProgress } from '@/shared/api/endpoints'
import { UploadBar } from '@/shared/components/UploadBar'

// readOnly — 공유받은 남의 세션(같은 그룹 공유): 올리기 · 지우기 대신 내 세션으로 가져오기를 둔다.
export function FilePanel({ sessionId, files, readOnly = false }: { sessionId: string; files: SessionFile[]; readOnly?: boolean }) {
  const qc = useQueryClient()
  const inputRef = useRef<HTMLInputElement>(null)
  const dirInputRef = useRef<HTMLInputElement>(null)
  const [expanded, setExpanded] = useState<number | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [pendingDelete, setPendingDelete] = useState<SessionFile | null>(null)
  const [importing, setImporting] = useState<number | 'inputs' | null>(null)
  const inputIds = files.filter((f) => f.kind === 'input').map((f) => f.id)

  const inc = useQuery({
    queryKey: ['session', sessionId, 'includes'],
    queryFn: () => getIncludeStatus(sessionId),
  })
  // 올리기 진행 · 멈추기 — 큰 덱은 몇 분이 걸린다(멈추면 서버는 아무것도 남기지 않는다)
  const [prog, setProg] = useState<UploadProgress | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const upload = useMutation({
    mutationFn: (fl: File[]) => {
      const ac = new AbortController()
      abortRef.current = ac
      setProg({ loaded: 0, total: fl.reduce((n, f) => n + f.size, 0) || null })
      return uploadFiles(sessionId, fl, { onProgress: setProg, signal: ac.signal })
    },
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['session', sessionId] }); inc.refetch() },
    onError: (e) => setErr(axios.isCancel(e) ? '올리기를 멈췄습니다.' : errorMessage(e)),
    onSettled: () => { setProg(null); abortRef.current = null },
  })
  // 받기 실패(주소 발급 · 받기 자체)를 화면에 — 받기 자체의 실패는 숨은 틀이 읽어 넘긴다(endpoints followLink)
  const download = (f: SessionFile) => downloadFile(sessionId, f.id, setErr).catch((e) => setErr(errorMessage(e)))
  const del = useMutation({
    mutationFn: (id: number) => deleteFile(sessionId, id),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['session', sessionId] }); inc.refetch() },
    onError: (e) => setErr(errorMessage(e)),
  })

  return (
    <Card>
      <CardHeader className="flex items-center justify-between">
        <span className="font-medium text-sm">파일 ({files.length})</span>
        {readOnly ? (
          // 한 번에 50개까지(서버 상한) — 넘으면 파일마다 가져온다
          inputIds.length > 0 && inputIds.length <= 50 && (
            <Button size="sm" variant={importing === 'inputs' ? 'primary' : 'ghost'} onClick={() => setImporting(importing === 'inputs' ? null : 'inputs')}
                    title="올린 파일(input) 전부를 내 세션으로 복사합니다 — *INCLUDE 가 딸린 덱은 이쪽으로 같이 가져가십시오">
              <CopyPlus size={14} /> 올린 파일 {inputIds.length}개 가져오기
            </Button>
          )
        ) : (
        <div className="flex items-center gap-1.5">
          <input ref={inputRef} type="file" multiple hidden onChange={(e) => {
            const fl = Array.from(e.target.files ?? [])
            if (fl.length) upload.mutate(fl)
            e.target.value = ''
          }} />
          {/* 폴더 업로드 — 하위 폴더에 인클루드를 둔 덱은 이쪽으로 올려야 경로가 보존된다.
              webkitdirectory 는 표준 속성이 아니라 React 타입에 없어 확장 속성으로 넘긴다. */}
          <input ref={dirInputRef} type="file" multiple hidden onChange={(e) => {
            const fl = Array.from(e.target.files ?? [])
            if (fl.length) upload.mutate(fl)
            e.target.value = ''
          }} {...({ webkitdirectory: '', directory: '' } as Record<string, string>)} />
          <Button size="sm" variant="ghost" onClick={() => dirInputRef.current?.click()} disabled={upload.isPending}
                  title="폴더째 올립니다 — *INCLUDE 가 하위 폴더를 가리키면 이쪽을 쓰십시오">
            <FolderUp size={14} /> 폴더
          </Button>
          <Button size="sm" variant="primary" onClick={() => inputRef.current?.click()} disabled={upload.isPending}>
            {upload.isPending ? <Spinner /> : <Upload size={14} />} 업로드
          </Button>
        </div>
        )}
      </CardHeader>
      {readOnly && importing === 'inputs' && (
        <div className="px-3 py-2 border-b border-border">
          <ImportPicker fromSessionId={sessionId} fileIds={inputIds} label="가져오기" />
        </div>
      )}
      <CardBody className="p-0">
        {upload.isPending && <UploadBar progress={prog} label="파일을 올리는 중" onCancel={() => abortRef.current?.abort()} />}
        {err && <div role="alert" className="px-3 py-2 text-xs text-danger border-b border-border whitespace-pre-line">{err}</div>}
        {/* 인클루드 검사가 실패하면 「빠진 것 없음」 이 아니다 — 못 쟀다고 말한다 */}
        {inc.isError && <QueryError className="m-2" error={inc.error} onRetry={() => inc.refetch()} what="*INCLUDE 검사를 하지 못했습니다" />}
        {/* 인클루드가 빠져 있으면 op 은 성공하고 산출물이 깨진다 — 실행 전에 보이게 한다. */}
        {inc.data && !inc.data.ok && (
          <div className="px-3 py-2 text-xs text-warning border-b border-border flex gap-2">
            <AlertTriangle size={14} className="shrink-0 mt-0.5" />
            <div className="space-y-0.5">
              <div className="font-medium">참조된 *INCLUDE 가 세션에 없습니다 — 그 파일도 올리십시오(하위 폴더면 '폴더' 버튼).</div>
              {Object.entries(inc.data.missing_by_file).map(([f, v]) => (
                <div key={f} className="mono">{f} → {v.missing.join(', ')}</div>
              ))}
            </div>
          </div>
        )}
        {/* 덱이 정의되지 않은 것을 가리키면 LS-DYNA 가 **키워드 단계에서** 죽는다 — `info` 는
            그것을 보고만 하고 rc=0 으로 끝내므로(그 rc 는 계약이다) 화면이 말해 줘야 한다.
            등급이 '단정' 인 것만 빨강으로 낸다. 인클루드를 못 읽어 단정할 수 없는 것은
            같은 자리에 주의색으로 낸다 — 오탐으로 보이면 사람은 배너를 통째로 무시한다. */}
        {(() => {
          const rows = files
            .map((f) => ({ name: f.filename, ref: (f.meta ?? {}).ref_dangling as RefDangling | undefined }))
            .filter((r) => r.ref && ((r.ref.count ?? 0) > 0 || (r.ref.damaged ?? 0) > 0))
          if (!rows.length) return null
          const certain = rows.filter((r) => r.ref!.grade === 'certain')
          const maybe = rows.filter((r) => r.ref!.grade !== 'certain')
          return (
            <>
              {certain.length > 0 && (
                <div className="px-3 py-2 text-xs text-danger border-b border-border flex gap-2">
                  <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                  <div className="space-y-0.5">
                    <div className="font-medium">정의되지 않은 것을 가리키는 덱이 있습니다 — LS-DYNA 가 키워드 단계에서 멈춥니다.</div>
                    {certain.map((r) => (
                      <div key={r.name} className="mono">
                        {r.name} → {r.ref!.count}건
                        {r.ref!.damaged ? ` (망가진 카드 ${r.ref!.damaged}건 포함)` : ''}
                        {r.ref!.top?.length ? ` · ${r.ref!.top.slice(0, 2).map((i) => `line ${i.line} ${i.keyword}`).join(', ')}` : ''}
                      </div>
                    ))}
                    <div className="text-muted">잡 제출은 막지 않습니다(경고만) — LS-DYNA 에 넣기 전에 고치십시오. <span className="mono">info &lt;덱&gt; --strict</span> 로 전부 볼 수 있습니다.</div>
                  </div>
                </div>
              )}
              {maybe.length > 0 && (
                <div className="px-3 py-2 text-xs text-warning border-b border-border flex gap-2">
                  <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                  <div className="space-y-0.5">
                    <div className="font-medium">이 덱 안에서 정의를 못 찾은 참조가 있습니다 — *INCLUDE 안에 있을 수 있어 단정하지 않습니다.</div>
                    {maybe.map((r) => (
                      <div key={r.name} className="mono">
                        {r.name} → {r.ref!.count}건
                        {r.ref!.unread_includes?.length ? ` · 안 읽은 인클루드: ${r.ref!.unread_includes.join(', ')}` : ''}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )
        })()}
        {!files.length ? (
          <EmptyState title="파일 없음" hint="K파일을 업로드하면 자동으로 정보를 분석합니다." />
        ) : (
          <ul className="divide-y divide-border">
            {files.map((f) => {
              const m = f.meta ?? {}
              const open = expanded === f.id
              return (
                <li key={f.id} className="text-sm">
                  <div className="flex items-center gap-2 px-3 py-2">
                    <button onClick={() => setExpanded(open ? null : f.id)} className="text-muted" aria-expanded={open} aria-label={`${f.filename} ${open ? '접기' : '자세히'}`}>
                      <ChevronRight size={14} className={open ? 'rotate-90 transition' : 'transition'} />
                    </button>
                    <FileText size={14} className="text-muted shrink-0" />
                    <span className="truncate flex-1">{f.filename}</span>
                    <FileKindBadge kind={f.kind} />
                    {typeof m.nodes === 'number' && <span className="text-xs text-muted">{m.nodes}N/{m.elements}E</span>}
                    {/* 3D 뷰어 — 요소가 있는 덱만(돌려 보기 · 부품 찾기 · 단면 넘겨 보기 · 다른 과제 덱과 비교) */}
                    {typeof m.elements === 'number' && m.elements > 0 && (
                      <Link to={`/sessions/${sessionId}/files/${f.id}/view`} title="3D 로 보기 · 부품 찾기 · 단면" aria-label={`${f.filename} 3D 로 보기`}
                            className="inline-flex h-8 items-center rounded-md px-2.5 text-fg hover:bg-surface">
                        <Box size={14} aria-hidden />
                      </Link>
                    )}
                    <Button size="sm" variant="ghost" onClick={() => download(f)} aria-label={`${f.filename} 내려받기`} title="내려받기"><Download size={14} aria-hidden /></Button>
                    {readOnly ? (
                      <Button size="sm" variant={importing === f.id ? 'primary' : 'ghost'} title="내 세션으로 가져오기" aria-label={`${f.filename} 내 세션으로 가져오기`} aria-expanded={importing === f.id}
                              onClick={() => setImporting(importing === f.id ? null : f.id)}><CopyPlus size={14} /></Button>
                    ) : (
                      <Button size="sm" variant="ghost" className="hover:text-danger" onClick={() => setPendingDelete(f)} aria-label={`${f.filename} 삭제`} title="삭제"><Trash2 size={14} aria-hidden /></Button>
                    )}
                  </div>
                  {readOnly && importing === f.id && (
                    <div className="px-9 pb-2"><ImportPicker fromSessionId={sessionId} fileIds={[f.id]} label="가져오기" /></div>
                  )}
                  {open && (
                    <div className="px-9 pb-3 text-xs text-muted space-y-1">
                      <div>크기: {fmtBytes(f.size_bytes)}</div>
                      {/* 같은 그룹 공유로 남의 세션에서 가져온 파일 — 어디서 왔는지 */}
                      {(() => {
                        const src = m.imported_from as { session_name?: string; filename?: string; owner?: string } | undefined
                        return src ? <div>가져옴: {src.owner ?? '?'} 의 「{src.session_name ?? '?'}」 · {src.filename}</div> : null
                      })()}
                      {m.parts !== undefined && <div>노드 {m.nodes} · 요소 {m.elements} · 파트 {m.parts}</div>}
                      {m.bbox_min && m.bbox_max && (
                        <div>bbox(요소 기준): [{m.bbox_min.map((n) => n.toFixed(1)).join(', ')}] → [{m.bbox_max.map((n) => n.toFixed(1)).join(', ')}]</div>
                      )}
                      {/* ★요소 번호가 겹쳐 리더가 잃은 요소가 있으면 **말한다**(DF-14). 솔리드 · 셸처럼 족을 건넌 번호는
                          LS-DYNA 는 받지만 이 도구는 한 표로 읽어 파트가 목록에서 조용히 빠졌다 — 덱을 쓰는 op 은 이 덱을 거절한다. */}
                      {!!m.modelmeta?.element_id_collisions && (
                        <div className="text-[11px] text-danger">
                          ⚠ 요소 번호가 겹쳐 앞 정의 {m.modelmeta.element_id_collisions.toLocaleString()}개를 잃었습니다
                          {m.modelmeta.parts_missing ? ` — 요소가 다 빠진 파트 ${m.modelmeta.parts_missing.toLocaleString()}개는 목록에 없습니다` : ''}.
                          덱을 쓰는 오퍼레이션은 이 덱을 거절합니다 — 겹친 번호를 옮긴 덱을 올리십시오.
                        </div>
                      )}
                      {/* ★고아 절점이 있으면 **말한다.** bbox 로 낙하판을 놓는 쪽이 `*NODE`
                          전체를 쓰면 기기 밖에 생긴다 — 현장에서 53mm 밖이었다. */}
                      {!!m.modelmeta?.orphan_nodes && (
                        <div className="text-[11px] text-danger">
                          ⚠ 고아 절점 {m.modelmeta.orphan_nodes.toLocaleString()}개 — 위 bbox 는
                          요소 기준입니다. `*NODE` 전체는
                          {m.modelmeta.bbox_all_min && m.modelmeta.bbox_all_max
                            ? ` [${m.modelmeta.bbox_all_min.map((n) => n.toFixed(1)).join(', ')}] → [${m.modelmeta.bbox_all_max.map((n) => n.toFixed(1)).join(', ')}]`
                            : ' 더 넓습니다'}
                          . 낙하판·접촉면은 **요소 기준**으로 놓으십시오.
                        </div>
                      )}
                      {/* ★2차 솔리드면 **말한다.** 기하를 믿을 수 없는 파트(geometry_basis null — 코너 차례를 모르는
                          ELFORM 25~28 · 칸이 모자란 카드)는 값이 비어 있다 — 플래그만 JSON 에 두면 화면을 보는 사람은
                          왜 비었는지 모른다. 코너로 잰 파트(TET10 · 20/27/64절점 육면체)는 휜 모서리를 곧게 본다는 것만 적는다.
                          (2026-10-16 까지는 리더가 앞 8칸만 담아 2차 파트 전부의 값이 틀렸다 — 실측 부피 -48.4%.) */}
                      {(() => {
                        const so = m.modelmeta?.second_order_solid_pids ?? []
                        const bad = so.filter((p) => p.geometry_basis == null)
                        const ok = so.filter((p) => p.geometry_basis === 'corners')
                        const list = (xs: typeof so) =>
                          xs.slice(0, 6).map((p) => `${p.pid}/ELFORM ${p.elform}`).join(', ') + (xs.length > 6 ? ' …' : '')
                        return (
                          <>
                            {!!bad.length && (
                              <div className="text-[11px] text-danger">
                                ⚠ 기하를 믿을 수 없는 2차 솔리드 파트 {bad.length}개 (PID {list(bad)}) — 그 파트의 부피·면적은
                                비어 있습니다(코너 차례를 모르는 ELFORM 이거나 절점 칸이 모자란 카드). 1차 요소 덱으로 재십시오.
                              </div>
                            )}
                            {!!ok.length && (
                              <div className="text-[11px] text-muted">
                                2차 솔리드 파트 {ok.length}개 (PID {list(ok)}) — 부피·면적은 코너로 잰 값입니다(휜 모서리는 곧게 봅니다).
                              </div>
                            )}
                          </>
                        )
                      })()}
                      {!!m.includes?.length && <div>*INCLUDE: {m.includes.join(', ')}</div>}
                      {!!m.part_titles?.length && <div>파트: {m.part_titles.slice(0, 5).join(' · ')}</div>}
                      {m.keyword_counts && (
                        <div className="flex flex-wrap gap-1 pt-1">
                          {Object.entries(m.keyword_counts).slice(0, 12).map(([k, v]) => (
                            <span key={k} className="rounded bg-bg px-1.5 py-0.5 mono">{k}:{v}</span>
                          ))}
                        </div>
                      )}
                      {m.info_error && <div className="text-danger">분석 오류: {m.info_error}</div>}
                      {hasTables(f.filename) && <TableAddress sessionId={sessionId} fileId={f.id} />}
                      {m.modelmeta && !m.modelmeta.error && (
                        <div className="pt-2 mt-1 border-t border-border">
                          <div className="font-medium text-fg mb-2">파트 연결도 · 메트릭</div>
                          <ConnectivityView sessionId={sessionId} fileId={f.id} meta={m.modelmeta} readOnly={readOnly}
                                            kfiles={files.filter((x) => /\.(k|key|dyn|inc|dynain)$/i.test(x.filename))} />
                        </div>
                      )}
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </CardBody>
      <ConfirmDialog
        open={pendingDelete !== null}
        title="파일 삭제"
        message={pendingDelete ? `'${pendingDelete.filename}' 파일을 삭제합니다. 되돌릴 수 없습니다.` : undefined}
        confirmLabel="삭제"
        danger
        onConfirm={() => {
          if (pendingDelete) del.mutate(pendingDelete.id)
          setPendingDelete(null)
        }}
        onCancel={() => setPendingDelete(null)}
      />
    </Card>
  )
}
