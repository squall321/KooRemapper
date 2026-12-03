// PreFit 기능·도구 카탈로그 — 실제 /operations(MCP와 동일 카탈로그)에 연결된 브랜딩 화면.
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Search, Box } from 'lucide-react'
import { getOperation, listOperations } from '@/shared/api/endpoints'
import type { OperationDetail } from '@/shared/api/types'
import { Badge, Card, CardBody, Input, Spinner } from '@/shared/ui/ui'
import { OptionReference } from './OptionReference'
import { QueryError } from '@/shared/components/QueryError'
import { CAT_LABEL, OP_KO, groupOps, opLabel } from '@/shared/lib/operations'
import { InvocationBadges } from '@/shared/components/Labels'

// PreFit 서사에서 앞세우는 카테고리(설계 선반영의 두 기둥)
const HOT_CATS = new Set(['material', 'deform'])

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
      {/* PreFit MCP 히어로 */}
      <div
        className="relative overflow-hidden rounded-xl p-6 mb-5 text-white"
        style={{ background: 'linear-gradient(135deg,#0E1A54,#141E3B 60%,#0B1440)' }}
      >
        <div className="mono text-[11px] tracking-[0.2em] uppercase" style={{ color: '#8FA0F0' }}>
          Capabilities · Model Context Protocol
        </div>
        <h1 className="mt-2 text-2xl font-extrabold leading-tight" style={{ letterSpacing: '-0.02em' }}>
          PreFit의 모든 기능은 <span style={{ color: '#FF8A6B' }}>MCP 도구로 열려 있습니다.</span>
        </h1>
        <p className="mt-2 text-sm leading-relaxed" style={{ color: '#B7C2E6', maxWidth: 640 }}>
          재료 교체부터 굽힘 응력 반영·메시 변환·해석 설정까지 — 모든 기능을 Claude 같은 AI에서 자연어로 호출할 수 있습니다.
          소수의 MCP 도구가 전체 기능을 감싸므로, 기능이 늘어도 같은 방식으로 바로 쓸 수 있습니다.
        </p>
        <div
          className="mono mt-4 inline-flex items-center gap-2 rounded-lg px-3 py-2 text-[12.5px]"
          style={{ background: 'rgba(255,255,255,0.07)', border: '1px solid rgba(143,160,240,0.3)', color: '#DDE4FF' }}
        >
          <span style={{ color: '#8592BC' }}>mcp ▸</span> run_operation(<b style={{ color: '#7FE0A0' }}>"matdb"</b>, {'{'} materials: […] {'}'})
        </div>
        <div className="mt-5 flex flex-wrap gap-6">
          {[
            [data?.length ?? '—', '기능 (op)'],
            [22, 'MCP 도구'],
            [525, '재료 DB'],
            [3, 'CLI · 웹 · MCP'],
          ].map(([n, l]) => (
            <div key={l as string}>
              <div className="mono text-xl font-extrabold tabular-nums">{n}</div>
              <div className="mono text-[11px] uppercase tracking-wide" style={{ color: '#8FA0F0' }}>{l}</div>
            </div>
          ))}
        </div>
        <div className="mt-5 h-1 rounded-full" style={{ background: 'linear-gradient(90deg,#2E5BFF,#23A7D6,#46C36A,#F4C33E,#F6883E,#E8402C)' }} />
      </div>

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
                    onClick={() => setSel(o.name)}
                  >
                    <CardBody className="py-3">
                      <div className="flex items-center gap-2 mb-1">
                        <Box size={14} style={{ color: HOT_CATS.has(o.category) ? '#FF5A3C' : undefined }} className={HOT_CATS.has(o.category) ? '' : 'text-primary'} />
                        <code className="text-sm font-medium">{o.name}</code>
                        <span className="ml-auto inline-flex items-center rounded px-1.5 py-0.5 text-[9px] font-bold tracking-wide mono" style={{ color: '#1E9E63', border: '1px solid rgba(30,158,99,0.4)' }}>
                          MCP
                        </span>
                        {o.requires_gmsh && <Badge tone="canceled">gmsh</Badge>}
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
    <div className="fixed inset-0 bg-black/50 grid place-items-center p-6 z-50" onClick={onClose}>
      <Card className="max-w-2xl w-full max-h-[80vh] overflow-auto" onClick={(e) => e.stopPropagation()}>
        <CardBody>
          {error ? <QueryError error={error} what="오퍼레이션 설명을 불러오지 못했습니다" /> : !data ? <Spinner /> : (
            <>
              <div className="flex items-center gap-2 mb-1">
                <code className="text-lg font-semibold">{data.name}</code>
                <InvocationBadges invocation={data.invocation} configStyle={data.config_style} />
                <span className="ml-auto inline-flex items-center rounded px-1.5 py-0.5 text-[9px] font-bold tracking-wide mono" style={{ color: '#1E9E63', border: '1px solid rgba(30,158,99,0.4)' }}>MCP</span>
              </div>
              {OP_KO[data.name] && <p className="text-sm mb-1">{OP_KO[data.name]}</p>}
              <p className="text-sm text-muted mb-3">{data.description}</p>
              <div className="mono text-[11px] text-muted mb-3 rounded-md p-2" style={{ background: 'var(--tw-prose-pre-bg,rgba(127,127,127,0.06))' }}>
                run_operation("{data.name}", {'{'} … {'}'})  <span className="opacity-60">· MCP로 동일 호출</span>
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
              <pre className="mono text-xs bg-bg rounded-md p-3 overflow-auto">{JSON.stringify(data.example.args, null, 2)}</pre>
              {data.notes && <p className="text-xs text-muted mt-3">{data.notes}</p>}
            </>
          )}
        </CardBody>
      </Card>
    </div>
  )
}
