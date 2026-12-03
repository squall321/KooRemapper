// 오퍼레이션 목록 — /operations 카탈로그(MCP 와 같은 표)를 분류별로 · 찾기 · 이름을 누르면 인자 · 옵션 표
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Search, Box } from 'lucide-react'
import { getOperation, listOperations } from '@/shared/api/endpoints'
import type { OperationDetail } from '@/shared/api/types'
import { Badge, Card, CardBody, Input, Spinner } from '@/shared/ui/ui'
import { OptionReference } from './OptionReference'
import { PageHeader } from '@/shared/components/PageHeader'
import { QueryError } from '@/shared/components/QueryError'
import { CAT_LABEL, OP_KO, groupOps, opLabel } from '@/shared/lib/operations'
import { InvocationBadges } from '@/shared/components/Labels'
import { Modal } from '@/shared/components/Modal'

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
        desc={`덱에 할 수 있는 일 ${data?.length ?? '–'}가지 — KooRemapper 엔진이 돌린다. 이름을 누르면 인자 · 옵션 표를 보고, 실행은 세션 화면의 「오퍼레이션 실행」 에서 합니다.`}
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
              <h2 className="text-sm font-semibold text-muted mb-2">
                {CAT_LABEL[cat] ?? cat} ({ops.length})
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
                      <div className="flex items-center gap-2 mb-1">
                        <Box size={14} className="text-primary" aria-hidden />
                        <code className="text-sm font-medium">{o.name}</code>
                        <span className="flex-1" />
                        {o.requires_gmsh && <Badge tone="canceled" title="gmsh 가 있어야 돈다">gmsh 필요</Badge>}
                      </div>
                      <p className="text-xs text-muted line-clamp-2">{opLabel(o.name, o.summary)}</p>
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
  return (
    <Modal open onClose={onClose} className="max-w-2xl" title={<code>{op}</code>} titleClassName="text-lg">
        <div>
          {error ? <QueryError error={error} what="오퍼레이션 설명을 불러오지 못했습니다" /> : !data ? <Spinner /> : (
            <>
              <div className="flex items-center gap-2 mb-1">
                <InvocationBadges invocation={data.invocation} configStyle={data.config_style} />
              </div>
              {OP_KO[data.name] && <p className="text-sm mb-1">{OP_KO[data.name]}</p>}
              <p className="text-sm text-muted mb-3">{data.description}</p>
              <p className="text-xs text-muted mb-3">
                실행은 세션 화면의 「오퍼레이션 실행」 에서 이 오퍼레이션을 고릅니다. Claude(MCP)에서는 <code>run_operation("{data.name}", …)</code> 로 같은 일을 합니다.
              </p>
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
              <pre className="mono text-xs bg-bg rounded-md p-3 overflow-auto">{JSON.stringify(data.example.args, null, 2)}</pre>
              {data.notes && <p className="text-xs text-muted mt-3">{data.notes}</p>}
            </>
          )}
        </div>
    </Modal>
  )
}
