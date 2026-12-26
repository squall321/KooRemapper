// 캠페인 목록 /campaigns — 이름 찾기(q) · 과제 거르기 · 쪽 넘김(전체 수), 새 캠페인 만들기(API 와 같은 칸 검사 · 같은 이름이면 그 캠페인으로). 거르기 · 쪽은 주소에 남는다
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Target, X } from 'lucide-react'
import { Badge, Button, Card, EmptyState, FormField, Input, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { Modal } from '@/shared/components/Modal'
import { fmtDate } from '@/shared/lib/cn'
import { conflictCampaignId, createCampaign, listCampaigns, type Campaign } from './api'
import { CampaignFieldsForm } from './CampaignFieldsForm'

const LIMIT = 25

export function CampaignsPage() {
  const [sp, setSp] = useSearchParams()
  const navigate = useNavigate()
  const q = sp.get('q') ?? ''
  const project = sp.get('project') ?? ''
  const offset = Math.max(0, Number(sp.get('offset')) || 0)
  const set = (patch: Record<string, string | number | null>) => {
    const n = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) { if (v === null || v === '' || v === 0) n.delete(k); else n.set(k, String(v)) }
    if (!('offset' in patch)) n.delete('offset')
    setSp(n, { replace: true })
  }
  const [creating, setCreating] = useState(sp.get('new') === '1')
  const deleted = (useLocation().state as { deleted?: string } | null)?.deleted
  const list = useQuery({
    queryKey: ['campaigns', q, project, offset],
    queryFn: () => listCampaigns({ q, project, limit: LIMIT, offset }),
    placeholderData: (prev) => prev,
  })
  const rows = list.data?.campaigns ?? []
  const filtered = !!(q || project)

  return (
    <div>
      <PageHeader
        title="캠페인"
        desc="한 과제 · 한 판의 런(각도 · 위치)을 묶어 반입 상태 · 건강 · 각도 분석 · 여유 · 비교 · 보고서용 묶음까지 봅니다. 캠페인은 만든 사람만 봅니다."
        actions={<Button variant="primary" onClick={() => setCreating(true)}><Plus size={16} aria-hidden /> 새 캠페인</Button>}
      />
      {deleted && <div role="status" className="mb-3 rounded border border-success/40 bg-success/10 px-3 py-2 text-xs">캠페인 「{deleted}」 을 지웠습니다 — 런에 묶였던 리포트는 남았습니다.</div>}
      <Card className="mb-4 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <FormField label="이름 찾기" className="w-64 max-w-full">
            <Lazy value={q} onCommit={(v) => set({ q: v })} placeholder="이름에 든 글" type="search" />
          </FormField>
          <FormField label="과제(같은 글)" className="w-48">
            <Lazy value={project} onCommit={(v) => set({ project: v })} placeholder="S26-X" />
          </FormField>
          {filtered && <Button variant="ghost" onClick={() => setSp(new URLSearchParams(), { replace: true })}><X size={15} aria-hidden /> 거르기 풀기</Button>}
        </div>
      </Card>

      {list.isLoading ? <div className="p-10 text-center"><Spinner /></div>
        : list.isError ? <QueryError error={list.error} onRetry={() => list.refetch()} what="캠페인 목록을 불러오지 못했습니다" />
        : !rows.length ? (
          filtered || offset
            ? <EmptyState title="걸리는 캠페인이 없습니다" hint="거르기를 풀거나 넓혀 보십시오." />
            : <EmptyState title="캠페인이 없습니다" hint="「새 캠페인」 으로 만들고, 런 목록(매니페스트)을 올린 뒤 런마다 리포트를 반입하십시오." />
        ) : (
          <>
            <Card className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-xs text-muted">
                  <tr className="text-left border-b border-border">
                    <th className="min-w-[12rem] px-3 py-2">이름</th>
                    <th className="px-2 py-2">과제 · 단계</th>
                    <th className="px-2 py-2">리포트 / 런</th>
                    <th className="px-2 py-2">DOE 전략</th>
                    <th className="px-2 py-2 whitespace-nowrap">두께 축</th>
                    <th className="px-2 py-2 text-right">낙하 높이(mm)</th>
                    <th className="px-2 py-2">만든 때</th>
                  </tr>
                </thead>
                <tbody>{rows.map((c) => <Row key={c.campaign_id} c={c} />)}</tbody>
              </table>
            </Card>
            <div className="mt-3 flex items-center gap-3">
              <Pagination className="flex items-center gap-2" offset={offset} limit={LIMIT} count={rows.length} total={list.data?.total}
                          onChange={(o) => set({ offset: o })} />
              {list.isFetching && <Spinner className="text-muted" />}
            </div>
          </>
        )}

      <CreateDialog open={creating} onClose={() => { setCreating(false); if (sp.get('new')) set({ new: null }) }}
                    onCreated={(c) => navigate(`/campaigns/${c.campaign_id}`)} />
    </div>
  )
}

function Row({ c }: { c: Campaign }) {
  return (
    <tr className="border-t border-border">
      <td className="px-3 py-2">
        <Link to={`/campaigns/${c.campaign_id}`} className="font-medium hover:text-primary hover:underline inline-flex items-center gap-1.5">
          <Target size={13} className="text-muted" aria-hidden /> {c.name}
        </Link>
      </td>
      <td className="px-2 py-2 text-xs">{c.project ?? '—'}{c.dev_rev ? <span className="whitespace-nowrap text-muted"> · {c.dev_rev}</span> : null}</td>
      <td className="px-2 py-2"><Arrived got={c.runs_reported ?? 0} of={c.runs_listed ?? 0} /></td>
      <td className="px-2 py-2 text-xs mono">{c.doe_strategy ?? '—'}</td>
      <td className="px-2 py-2">{c.thickness_axis ? <Badge>{c.thickness_axis}</Badge> : <span className="text-muted">—</span>}</td>
      <td className="px-2 py-2 text-right tabular-nums">{c.drop_height_mm ?? '—'}</td>
      <td className="px-2 py-2 text-xs text-muted whitespace-nowrap">{fmtDate(c.created_at)}</td>
    </tr>
  )
}

/** 런 목록 가운데 리포트가 온 몫 — 막대와 수 */
function Arrived({ got, of }: { got: number; of: number }) {
  if (!of) return <span className="text-xs text-muted">런 없음</span>
  return (
    <span className="flex items-center gap-2 whitespace-nowrap tabular-nums">
      <span className="h-1.5 w-16 overflow-hidden rounded-full bg-fg/10" aria-hidden><span className="block h-full rounded-full bg-primary" style={{ width: `${(100 * got) / of}%` }} /></span>
      {got} / {of}
    </span>
  )
}

/** 친 뒤 잠깐 기다렸다 올리는 칸 — 글자마다 묻지 않는다 */
function Lazy({ value, onCommit, ...rest }: { value: string; onCommit: (v: string) => void; placeholder?: string; type?: string; id?: string }) {
  const [text, setText] = useState(value)
  useEffect(() => { setText(value) }, [value])
  useEffect(() => {
    if (text === value) return
    const t = setTimeout(() => onCommit(text), 400)
    return () => clearTimeout(t)
  }, [text]) // eslint-disable-line react-hooks/exhaustive-deps
  return <Input value={text} onChange={(e) => setText(e.target.value)} {...rest} />
}

function CreateDialog({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: (c: Campaign) => void }) {
  const qc = useQueryClient()
  const [errors, setErrors] = useState<string[]>([])
  const create = useMutation({
    mutationFn: createCampaign,
    onSuccess: (c) => { qc.invalidateQueries({ queryKey: ['campaigns'] }); onCreated(c) },
  })
  const dup = conflictCampaignId(create.error)
  const close = () => { create.reset(); setErrors([]); onClose() }
  return (
    <Modal open={open} onClose={close} title="새 캠페인" className="max-w-2xl">
      <CampaignFieldsForm id="campaign-create" onSubmit={({ body, errors: errs }) => {
        setErrors(errs)
        if (!errs.length) create.mutate(body as Parameters<typeof createCampaign>[0])
      }}>
        {errors.length > 0 && (
          <ul role="alert" className="list-disc pl-5 text-xs text-danger">{errors.map((e) => <li key={e}>{e}</li>)}</ul>
        )}
        {create.isError && (dup
          ? <div role="alert" className="rounded border border-warning/40 bg-warning/10 px-3 py-2 text-xs">
              같은 이름의 캠페인이 이미 있습니다 — <Link to={`/campaigns/${dup}`} className="text-primary underline" onClick={close}>그 캠페인 열기</Link>
            </div>
          : <QueryError error={create.error} what="캠페인을 만들지 못했습니다" />)}
        <div className="flex justify-end gap-2 pt-1">
          <Button type="button" variant="ghost" onClick={close}>취소</Button>
          <Button type="submit" variant="primary" disabled={create.isPending}>{create.isPending ? <Spinner /> : <Plus size={15} aria-hidden />} 만들기</Button>
        </div>
      </CampaignFieldsForm>
    </Modal>
  )
}
