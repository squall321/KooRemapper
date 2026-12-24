// 세션 목록 — 이름 · 설명 · 과제로 찾기 · 내 것/공유받은 것 거르기 · total 로 쪽 넘김(거르기 · 쪽은 주소에) · 새 세션(이름 · 설명 · 공개 범위)
import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FolderOpen, Plus, FileText, Search, Users } from 'lucide-react'
import { createSession, listSessions } from '@/shared/api/endpoints'
import type { SessionVisibility } from '@/shared/api/types'
import { Badge, Button, Card, CardBody, EmptyState, FormField, Input, Select, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { fmtDate } from '@/shared/lib/cn'
import { errorMessage } from '@/shared/api/client'
import { useAuth } from '@/shared/auth/AuthContext'
import { VIS_LABEL } from './sharing'

const LIMIT = 24
type Scope = 'all' | 'mine' | 'shared'
const SCOPES: [Scope, string][] = [['all', '모두'], ['mine', '내 세션'], ['shared', '공유받은 세션']]

export function SessionsPage() {
  const [sp, setSp] = useSearchParams()
  const q = sp.get('q') ?? ''
  const scope = (sp.get('scope') ?? 'all') as Scope
  const offset = Math.max(0, Number(sp.get('offset')) || 0)
  const set = (patch: Record<string, string | number | null>) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === '' || v === 0 || (k === 'scope' && v === 'all')) next.delete(k)
      else next.set(k, String(v))
    }
    setSp(next, { replace: true })
  }
  // 찾기 칸은 친 뒤 잠깐 기다렸다 묻는다(글자마다 묻지 않게)
  const [text, setText] = useState(q)
  useEffect(() => { setText(q) }, [q])
  useEffect(() => {
    if (text === q) return
    const t = setTimeout(() => set({ q: text, offset: null }), 300)
    return () => clearTimeout(t)
  }, [text]) // eslint-disable-line react-hooks/exhaustive-deps

  const { data, isLoading, isFetching, isError, error, refetch } = useQuery({
    queryKey: ['sessions', 'list', q, scope, offset],
    queryFn: () => listSessions({ q, scope, limit: LIMIT, offset }),
    placeholderData: (prev) => prev,
  })
  const open = sp.get('new') === '1'
  const filtered = !!q || scope !== 'all'

  return (
    <div>
      <PageHeader
        title="세션"
        desc="업로드한 K파일과 작업 결과를 묶어 관리하는 프로젝트 단위입니다."
        actions={<Button variant="primary" onClick={() => set({ new: open ? null : 1 })} aria-expanded={open}><Plus size={16} aria-hidden /> 새 세션</Button>}
      />

      {open && <CreateSession onClose={() => set({ new: null })} />}

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="relative w-full max-w-sm">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden />
          <Input className="pl-9" type="search" placeholder="이름 · 설명 · 과제로 찾기" value={text}
                 onChange={(e) => setText(e.target.value)} aria-label="세션 찾기" />
        </div>
        <div className="flex rounded-md border border-border p-0.5 text-sm" role="radiogroup" aria-label="보이는 세션">
          {SCOPES.map(([v, l]) => (
            <button key={v} type="button" role="radio" aria-checked={scope === v} onClick={() => set({ scope: v, offset: null })}
                    className={scope === v ? 'rounded px-2.5 py-1 bg-primary/15 text-primary font-medium' : 'rounded px-2.5 py-1 text-muted hover:text-fg'}>
              {l}
            </button>
          ))}
        </div>
        {data && <span className="text-xs text-muted" aria-live="polite">{filtered ? `걸린 세션 ${data.total}` : `전체 ${data.total}`}</span>}
        {isFetching && !isLoading && <Spinner className="text-muted" />}
      </div>

      {isLoading ? (
        <div className="p-10 text-center"><Spinner /></div>
      ) : isError ? (
        <QueryError error={error} onRetry={() => refetch()} what="세션 목록을 불러오지 못했습니다" />
      ) : !data?.items.length ? (
        filtered
          ? <EmptyState title="걸리는 세션이 없습니다" hint="찾는 글을 바꾸거나 거르기를 「모두」 로 두십시오." />
          : <EmptyState title="세션이 없습니다" hint="새 세션을 만들어 K파일을 업로드하십시오." />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {data.items.map((s) => (
              <Link key={s.id} to={`/sessions/${s.id}`}>
                <Card className="hover:border-primary transition h-full">
                  <CardBody>
                    <div className="flex items-center gap-2 mb-2">
                      <FolderOpen size={18} className="text-primary shrink-0" aria-hidden />
                      <span className="font-medium truncate flex-1">{s.name}</span>
                      {s.mine === false
                        ? <Badge tone="running"><Users size={11} className="mr-1" aria-hidden />공유받음</Badge>
                        : s.visibility && <Badge>{VIS_LABEL[s.visibility]}</Badge>}
                    </div>
                    {s.derived_from?.kind === 'app' && (
                      <p className="text-xs mb-1 truncate"><Badge tone="running" title="부품 앱이 돌려준 덱">{s.derived_from.app}</Badge> {[s.derived_from.item, s.derived_from.revision].filter(Boolean).join(' · ')}</p>
                    )}
                    {s.main_deck && (
                      <p className="text-xs text-muted mb-2 truncate" title="주 덱">{s.main_deck.filename}{s.main_deck.parts != null && ` · 파트 ${s.main_deck.parts.toLocaleString()}개`}</p>
                    )}
                    {s.description && <p className="text-xs text-muted line-clamp-2 mb-2">{s.description}</p>}
                    <div className="flex items-center gap-3 text-xs text-muted">
                      <span className="flex items-center gap-1"><FileText size={12} aria-hidden /> {s.file_count ?? 0} 파일</span>
                      <span>{fmtDate(s.updated_at)}</span>
                      {s.task_key && <span className="truncate" title="허브 과제">{s.task_key}</span>}
                      {s.mine === false && s.owner && <span className="truncate">{s.owner.display_name || s.owner.email}</span>}
                    </div>
                  </CardBody>
                </Card>
              </Link>
            ))}
          </div>
          <Pagination className="mt-4 flex items-center gap-2" offset={offset} limit={LIMIT} count={data.items.length}
                      total={data.total} onChange={(o) => set({ offset: o })} />
        </>
      )}
    </div>
  )
}

/** 새 세션 — 이름 · 설명 · 공개 범위(기본 같은 그룹 · 그룹이 비면 비공개를 권한다). 만들면 그 세션으로 간다. */
function CreateSession({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const { user } = useAuth()
  const [name, setName] = useState('')
  const [desc, setDesc] = useState('')
  const [vis, setVis] = useState<SessionVisibility>('department')
  const [err, setErr] = useState<string | null>(null)
  const create = useMutation({
    mutationFn: () => createSession(name.trim() || '새 세션', desc.trim() || undefined, vis),
    onSuccess: (s) => { qc.invalidateQueries({ queryKey: ['sessions'] }); navigate(`/sessions/${s.id}`) },
    onError: (e) => setErr(errorMessage(e)),
  })
  return (
    <Card className="mb-4">
      <CardBody>
        <form className="grid gap-3 sm:grid-cols-[1fr_12rem]" onSubmit={(e) => { e.preventDefault(); create.mutate() }}>
          <FormField label="세션 이름">
            <Input autoFocus placeholder="예: S26 브래킷 낙하 dv1" value={name} maxLength={255} onChange={(e) => setName(e.target.value)} />
          </FormField>
          <FormField label="공개 범위" hint={vis === 'department' && !user?.department ? '내 그룹이 비어 있어 아무에게도 안 보입니다' : undefined}>
            <Select value={vis} onChange={(e) => setVis(e.target.value as SessionVisibility)}>
              {(['private', 'department', 'company'] as SessionVisibility[]).map((v) => <option key={v} value={v}>{VIS_LABEL[v]}</option>)}
            </Select>
          </FormField>
          <FormField label="설명(선택)" className="sm:col-span-2">
            <Input placeholder="무엇을 하는 세션인지 한 줄" value={desc} onChange={(e) => setDesc(e.target.value)} />
          </FormField>
          {err && <div role="alert" className="sm:col-span-2 text-xs text-danger whitespace-pre-line">{err}</div>}
          <div className="sm:col-span-2 flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>취소</Button>
            <Button type="submit" variant="primary" disabled={create.isPending}>{create.isPending ? <Spinner /> : <Plus size={15} aria-hidden />} 만들기</Button>
          </div>
        </form>
      </CardBody>
    </Card>
  )
}
