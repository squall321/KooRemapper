// 세션 기본기 — 이름 · 설명 고치기(제자리 편집)와 지우기(위험 확인 — 파일 · 작업 · 리포트까지). 주인만 그린다
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Pencil, Trash2 } from 'lucide-react'
import { deleteSession, updateSession } from '@/shared/api/endpoints'
import type { SessionSummary } from '@/shared/api/types'
import { errorMessage } from '@/shared/api/client'
import { Button, Card, CardBody, FormField, Input, Spinner } from '@/shared/ui/ui'
import { ConfirmDialog } from '@/shared/components/ConfirmDialog'

/** 머리 오른쪽 단추 둘 — 편집 · 지우기. 편집을 누르면 onEdit 으로 편집 칸을 연다. */
export function SessionActionButtons({ session, onEdit }: { session: SessionSummary; onEdit: () => void }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [confirm, setConfirm] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const del = useMutation({
    mutationFn: () => deleteSession(session.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['sessions'] })
      qc.removeQueries({ queryKey: ['session', session.id] })
      navigate('/sessions', { replace: true })
    },
    onError: (e) => setErr(errorMessage(e)),
  })
  return (
    <div className="flex flex-col items-end gap-1">
      <div className="flex gap-1.5">
        <Button size="sm" variant="outline" onClick={onEdit}><Pencil size={13} aria-hidden /> 이름 · 설명</Button>
        <Button size="sm" variant="ghost" className="px-2 text-muted hover:text-danger" onClick={() => setConfirm(true)} disabled={del.isPending} aria-label="세션 삭제" title="세션 삭제">
          {del.isPending ? <Spinner /> : <Trash2 size={15} aria-hidden />}
        </Button>
      </div>
      {err && <div role="alert" className="text-xs text-danger whitespace-pre-line">{err}</div>}
      <ConfirmDialog
        open={confirm}
        title="세션 삭제"
        message={`'${session.name}' 세션과 그 안의 파일 ${session.file_count ?? 0}개 · 작업 · 리포트를 모두 지웁니다. 도는 작업은 먼저 멈춥니다.\n되돌릴 수 없습니다.`}
        confirmLabel="삭제"
        danger
        onConfirm={() => { setConfirm(false); del.mutate() }}
        onCancel={() => setConfirm(false)}
      />
    </div>
  )
}

/** 이름 · 설명 편집 칸 — 저장하면 닫힌다. 설명을 비우면 지운다. */
export function SessionEditor({ session, onClose }: { session: SessionSummary; onClose: () => void }) {
  const qc = useQueryClient()
  const [name, setName] = useState(session.name)
  const [desc, setDesc] = useState(session.description ?? '')
  const [err, setErr] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => updateSession(session.id, { name: name.trim(), description: desc }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['session', session.id] })
      qc.invalidateQueries({ queryKey: ['sessions'] })
      onClose()
    },
    onError: (e) => setErr(errorMessage(e)),
  })
  return (
    <Card className="mb-4">
      <CardBody>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (name.trim()) save.mutate() }}>
          <FormField label="세션 이름">
            <Input value={name} maxLength={255} onChange={(e) => setName(e.target.value)} autoFocus />
          </FormField>
          <FormField label="설명" hint="비우면 설명을 지웁니다.">
            {/* 공용 Textarea 는 고정폭 글꼴(설정 편집용) — 설명은 보통 글꼴로 */}
            <textarea rows={3} value={desc} onChange={(e) => setDesc(e.target.value)}
                      className="w-full rounded-md border border-border bg-surface px-3 py-2 text-sm outline-none focus:border-primary" />
          </FormField>
          {err && <div role="alert" className="text-xs text-danger whitespace-pre-line">{err}</div>}
          <div className="flex justify-end gap-2">
            <Button type="button" size="sm" variant="ghost" onClick={onClose}>취소</Button>
            <Button type="submit" size="sm" variant="primary" disabled={!name.trim() || save.isPending}>
              {save.isPending ? <Spinner /> : null} 저장
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  )
}
