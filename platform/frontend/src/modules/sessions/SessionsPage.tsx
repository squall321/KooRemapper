import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FolderOpen, Plus, FileText, Users } from 'lucide-react'
import { createSession, listSessions } from '@/shared/api/endpoints'
import { Badge, Button, Card, CardBody, EmptyState, Input, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { fmtDate } from '@/shared/lib/cn'
import { errorMessage } from '@/shared/api/client'
import { VIS_LABEL } from './sharing'
import { QueryError } from '@/shared/components/QueryError'

export function SessionsPage() {
  const qc = useQueryClient()
  const { data, isLoading, isError, error, refetch } = useQuery({ queryKey: ['sessions'], queryFn: () => listSessions() })
  const [name, setName] = useState('')
  const [open, setOpen] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const create = useMutation({
    mutationFn: () => createSession(name || '새 세션'),
    onSuccess: () => { setErr(null); setName(''); setOpen(false); qc.invalidateQueries({ queryKey: ['sessions'] }) },
    onError: (e) => setErr(errorMessage(e)),
  })

  return (
    <div>
      <PageHeader
        title="세션"
        desc="업로드한 K파일과 작업 결과를 묶어 관리하는 프로젝트 단위입니다."
        actions={<Button variant="primary" onClick={() => setOpen((o) => !o)}><Plus size={16} /> 새 세션</Button>}
      />

      {open && (
        <Card className="mb-4">
          <CardBody className="flex gap-2">
            <Input autoFocus placeholder="세션 이름" value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && create.mutate()} />
            <Button variant="primary" onClick={() => create.mutate()} disabled={create.isPending}>생성</Button>
          </CardBody>
          {err && <div className="px-4 pb-3 text-xs text-danger whitespace-pre-line">{err}</div>}
        </Card>
      )}

      {data?.truncated && (
        <p className="mb-2 text-xs text-muted">{data.items.length} / 전체 {data.total} — 최근 수정한 세션만 보인다</p>
      )}
      {isLoading ? (
        <div className="p-10 text-center"><Spinner /></div>
      ) : isError ? (
        <QueryError error={error} onRetry={() => refetch()} what="세션 목록을 불러오지 못했습니다" />
      ) : !data?.items.length ? (
        <EmptyState title="세션이 없습니다" hint="새 세션을 만들어 K파일을 업로드하세요." />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {data.items.map((s) => (
            <Link key={s.id} to={`/sessions/${s.id}`}>
              <Card className="hover:border-primary transition h-full">
                <CardBody>
                  <div className="flex items-center gap-2 mb-2">
                    <FolderOpen size={18} className="text-primary" />
                    <span className="font-medium truncate flex-1">{s.name}</span>
                    {s.mine === false
                      ? <Badge tone="running"><Users size={11} className="mr-1" />공유받음</Badge>
                      : s.visibility && <Badge>{VIS_LABEL[s.visibility]}</Badge>}
                  </div>
                  {s.description && <p className="text-xs text-muted line-clamp-2 mb-2">{s.description}</p>}
                  <div className="flex items-center gap-3 text-xs text-muted">
                    <span className="flex items-center gap-1"><FileText size={12} /> {s.file_count ?? 0} 파일</span>
                    <span>{fmtDate(s.updated_at)}</span>
                    {s.mine === false && s.owner && <span className="truncate">{s.owner.display_name || s.owner.email}</span>}
                  </div>
                </CardBody>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
