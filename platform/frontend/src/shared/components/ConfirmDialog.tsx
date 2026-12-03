// 확인 창 — 지우기 같은 되돌릴 수 없는 일은 danger 로(위험 색 제목 · 확인 단추) · Escape/취소로 닫고 초점은 취소 단추에서 시작한다
import { AlertTriangle } from 'lucide-react'
import { Button } from '@/shared/ui/ui'
import { Modal } from './Modal'

interface ConfirmDialogProps {
  open: boolean
  title: string
  message?: string
  confirmLabel?: string
  danger?: boolean
  onConfirm: () => void
  onCancel: () => void
}

export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = '확인',
  danger = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  return (
    <Modal
      open={open}
      onClose={onCancel}
      title={<>{danger && <AlertTriangle size={16} aria-hidden />}{title}</>}
      titleClassName={danger ? 'text-danger' : undefined}
      initialFocus="[data-autofocus]"
    >
      <div className="space-y-4">
        {message && <p className="text-sm text-muted whitespace-pre-line">{message}</p>}
        <div className="flex justify-end gap-2">
          {/* 되돌릴 수 없는 일은 취소에 먼저 초점 — Enter 한 번에 지워지지 않게 */}
          <Button variant="ghost" size="sm" onClick={onCancel} data-autofocus>
            취소
          </Button>
          <Button variant={danger ? 'danger' : 'primary'} size="sm" onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </Modal>
  )
}
