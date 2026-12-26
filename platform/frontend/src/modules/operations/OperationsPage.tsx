// 오퍼레이션 목록 — /operations 카탈로그(MCP 와 같은 표)를 분류별로 · 찾기 · 이름을 누르면 인자 · 옵션 표
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Search, Play } from 'lucide-react'
import { getOperation, listOperations } from '@/shared/api/endpoints'
import type { OperationDetail } from '@/shared/api/types'
import { Badge, Button, Card, CardBody, Input, Spinner } from '@/shared/ui/ui'
import { SessionPicker } from '@/modules/sessions/SessionPicker'
import { RichText } from '@/shared/components/RichText'
import { OptionReference } from './OptionReference'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { CAT_LABEL, OP_KO, groupOps, opLabel, opTitle } from '@/shared/lib/operations'
import { InvocationBadges } from '@/shared/components/Labels'
import { Modal } from '@/shared/components/Modal'

/** 줄표 뒤의 덧붙임(없으면 빈 글) */
const more = (name: string, summary: string) => opLabel(name, summary).split(' — ').slice(1).join(' — ')

export function OperationsPage() {
  const { data, isLoading, isError, error, refetch } = useQuery({ queryKey: ['operations'], queryFn: listOperations })
  const [q, setQ] = useState('')
  const [sel, setSel] = useState<string | null>(null)

  const { groups, shown } = useMemo(() => {
    const ql = q.trim().toLowerCase()
    const filtered = (data ?? []).filter(
      (o) => o.name.toLowerCase().includes(ql) || o.summary.toLowerCase().includes(ql) || (OP_KO[o.name] ?? '').includes(q),
    )
    return { groups: groupOps(filtered), shown: filtered.length }
  }, [data, q])

  return (
    <div>
      <PageHeader
        title="오퍼레이션 목록"
        desc={`덱에 할 수 있는 일 ${data?.length ?? '–'}가지 — KooRemapper 엔진이 돌립니다. 이름을 누르면 인자 · 옵션 표를 보고, 「이 세션에서 돌리기」 로 세션을 골라 예제를 채운 실행 폼으로 갑니다.`}
      />

      <div className="flex items-center gap-3 mb-4">
        <div className="relative flex-1 max-w-sm">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <Input className="pl-9" placeholder="기능 검색 — 재료, 굽힘, 메시, prestress…" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <span className="mono text-xs text-muted whitespace-nowrap"><b className="text-fg">{shown}</b> 개 기능</span>
      </div>

      {isLoading ? (
        <div className="p-10 text-center"><Spinner /></div>
      ) : isError ? (
        <QueryError error={error} onRetry={() => refetch()} what="오퍼레이션 목록을 불러오지 못했습니다" />
      ) : (
        <div className="space-y-6">
          {groups.map(([cat, ops]) => (
            <div key={cat}>
              <h2 className="mb-2 text-base font-semibold">
                {CAT_LABEL[cat] ?? cat} <span className="text-[13px] font-normal text-muted">{ops.length}</span>
              </h2>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {ops.map((o) => (
                  <Card
                    key={o.name}
                    className="cursor-pointer hover:border-primary transition"
                    role="button"
                    tabIndex={0}
                    aria-label={`${o.name} — ${opLabel(o.name, o.summary)} 설명 보기`}
                    onClick={() => setSel(o.name)}
                    onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSel(o.name) } }}
                  >
                    <CardBody className="py-3">
                      <h3 className="text-sm font-medium leading-snug">{opTitle(o.name, o.summary)}</h3>
                      {more(o.name, o.summary) && <p className="mt-0.5 line-clamp-2 text-[13px] text-muted">{more(o.name, o.summary)}</p>}
                      <div className="mt-1.5 flex items-center gap-2">
                        <code className="text-xs text-muted">{o.name}</code>
                        {o.requires_gmsh && <Badge title="gmsh 가 있어야 돕니다">gmsh 필요</Badge>}
                      </div>
                    </CardBody>
                  </Card>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {sel && <OperationDetailModal op={sel} onClose={() => setSel(null)} />}
    </div>
  )
}

function OperationDetailModal({ op, onClose }: { op: string; onClose: () => void }) {
  const { data, error } = useQuery<OperationDetail>({ queryKey: ['operation', op], queryFn: () => getOperation(op) })
  const navigate = useNavigate()
  const [sid, setSid] = useState('')
  return (
    <Modal open onClose={onClose} className="max-w-2xl" title={<>{opTitle(op)} <code className="text-sm font-normal text-muted">{op}</code></>} titleClassName="text-lg">
        <div>
          {error ? <QueryError error={error} what="오퍼레이션 설명을 불러오지 못했습니다" /> : !data ? <Spinner /> : (
            <>
              <div className="flex items-center gap-2 mb-1">
                <InvocationBadges invocation={data.invocation} configStyle={data.config_style} />
              </div>
              {more(data.name, data.summary) && <p className="text-sm mb-1">{more(data.name, data.summary)}</p>}
              <p className="text-sm text-muted mb-3">{data.description}</p>
              <div className="rounded-md border border-border bg-bg p-2 mb-3 space-y-1.5" role="group" aria-label="이 세션에서 돌리기">
                <div className="text-xs font-medium">이 세션에서 돌리기 — 세션을 고르면 실행 폼이 예제로 채워진 채 열립니다</div>
                <div className="flex flex-wrap items-center gap-2">
                  <SessionPicker scope="mine" value={sid} onChange={(id) => setSid(id)} placeholder="돌릴 내 세션…" />
                  <Button size="sm" variant="primary" disabled={!sid}
                          onClick={() => navigate(`/sessions/${sid}?op=${encodeURIComponent(data.name)}&example=1`)}>
                    <Play size={13} aria-hidden /> 이 세션에서 돌리기
                  </Button>
                </div>
                <p className="text-[11px] text-muted">Claude(MCP)에서는 <code>run_operation("{data.name}", …)</code> 로 같은 일을 합니다.</p>
              </div>
              <h3 className="text-xs font-semibold text-muted mb-1">인자</h3>
              <div className="space-y-1 mb-3">
                {data.params.map((p) => (
                  <div key={p.name} className="text-xs flex gap-2">
                    <code className={p.required ? 'text-fg font-medium' : 'text-muted'}>{p.name}{p.required ? '*' : ''}</code>
                    <span className="text-muted">{p.type}</span>
                    <span className="text-muted flex-1">{p.description}</span>
                  </div>
                ))}
              </div>
              {(data.keys?.length || data.presets?.length) ? (
                <>
                  <h3 className="text-xs font-semibold text-muted mb-1 mt-3">옵션/키 레퍼런스</h3>
                  <OptionReference keys={data.keys} presets={data.presets} />
                </>
              ) : null}
              <h3 className="text-xs font-semibold text-muted mb-1 mt-3">예제 args</h3>
              {data.example.note && <p className="text-xs text-muted mb-1">{data.example.note}{data.example_folder ? ` · 리포의 ${data.example_folder}` : ''}</p>}
              <pre className="mono text-xs bg-bg rounded-md p-3 overflow-auto">{JSON.stringify(data.example.args, null, 2)}</pre>
              {data.notes && <RichText text={data.notes} className="mt-3 text-xs leading-relaxed text-muted" />}
            </>
          )}
        </div>
    </Modal>
  )
}
