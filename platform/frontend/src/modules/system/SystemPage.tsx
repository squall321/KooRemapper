import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Activity, Database, Cpu, Box, Boxes, ShieldCheck, ShieldOff,
  UserPlus, UserX, Check, X, Copy, Plug, Terminal, Monitor, ListChecks,
} from 'lucide-react'
import { api, unwrap, errorMessage } from '@/shared/api/client'
import { Badge, Card, CardBody, CardHeader, Spinner } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { cn } from '@/shared/lib/cn'
import { useAuth } from '@/shared/auth/AuthContext'
import { OntologySyncCard } from './OntologySyncCard'
import { PanelBoundary } from '@/shared/components/ErrorBoundary'

// ---- API response shapes (from /system/status & /system/capabilities) ----
type SystemStatus = {
  version: string
  env: string
  api: { ok: boolean; port: number }
  database: { ok: boolean }
  /** alive 가 false 면 대기 잡이 돌지 않는다 — note 가 까닭이다. 심장 박동은 1초쯤마다 뛴다 */
  worker: { concurrency: number; queued: number; running: number; alive?: boolean; beat_age_s?: number | null; note?: string | null }
  binary: { present: boolean; path: string }
  gmsh: { available: boolean; note?: string }
  mcp: { port: number; url: string | null; url_note?: string | null }
  rate_limit: { enabled: boolean }
  signup: { enabled: boolean }
  operations: number
  // 최근 외부 잡(7-1)으로 반입된 리포트가 실어 온 후처리 판 · 매니페스트가 관측한 SIF — null 은 「못 셌다」, [] 는 「그 기간에 없다」
  postprocess_versions?: PostprocessVersion[] | null
  postprocess_versions_total?: number | null
  postprocess_versions_truncated?: boolean | null
  postprocess_versions_window_days?: number
  observed_images?: { post: ObservedImage[]; manifest_node_pre: ObservedImage[] } | null
  observed_images_total?: { post: number; manifest_node_pre: number } | null
  observed_images_truncated?: boolean | null
}
type PostprocessVersion = { name: string | null; adapter: string | null; version: string; n: number; last_at: string | null }
type ObservedImage = { sha256: string | null; version: string | null; kooremapper_commit?: string | null; n: number; nodes: number; last_at: string | null }
type ParityRow = { feature: string; web: boolean; mcp: boolean; note?: string }
type OntologyState = {
  enabled: boolean
  source: 'option' | 'inferred'
  reason: string
  missing: string[]
}
type Capabilities = {
  operations: number
  mcp_tools?: number
  /** 과제·개정 기능의 스위치 상태. 서버가 **사유까지** 준다 — 꺼졌으면 왜 꺼졌는지. */
  ontology?: OntologyState
  parity: ParityRow[]
  mcp_url?: string | null
  mcp_add_hint: string
  mcp_desktop_hint: string
}

const getStatus = async () => unwrap<SystemStatus>((await api.get('/system/status')).data)
const getCapabilities = async () => unwrap<Capabilities>((await api.get('/system/capabilities')).data)

// ---- small presentational helpers ----
function OkBadge({ ok, on = '정상', off = '오류' }: { ok: boolean; on?: string; off?: string }) {
  return (
    <Badge tone={ok ? 'succeeded' : 'failed'}>
      {ok ? <Check size={11} className="mr-0.5" /> : <X size={11} className="mr-0.5" />}
      {ok ? on : off}
    </Badge>
  )
}

function StatCard({
  icon, label, value, badge,
}: { icon: React.ReactNode; label: string; value?: React.ReactNode; badge?: React.ReactNode }) {
  return (
    <Card>
      <CardBody className="flex items-start gap-3">
        <div className="text-muted mt-0.5">{icon}</div>
        <div className="min-w-0 flex-1">
          <div className="text-xs text-muted">{label}</div>
          {value !== undefined && <div className="text-lg font-semibold leading-tight mt-0.5 truncate">{value}</div>}
          {badge && <div className="mt-1.5">{badge}</div>}
        </div>
      </CardBody>
    </Card>
  )
}

function CopyBtn({ text }: { text: string }) {
  const [done, setDone] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout>>()
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current) }, [])
  const onCopy = async () => {
    try { await navigator.clipboard.writeText(text) } catch { return }
    setDone(true)
    if (timer.current) clearTimeout(timer.current)  // reset, don't orphan, on rapid re-copy
    timer.current = setTimeout(() => setDone(false), 1500)
  }
  return (
    <button
      type="button"
      onClick={onCopy}
      className="inline-flex items-center gap-1 shrink-0 rounded-md border border-border px-2.5 h-8 text-xs font-medium hover:bg-surface transition"
    >
      {done ? <Check size={13} className="text-success" /> : <Copy size={13} />}
      {done ? '복사됨' : '복사'}
    </button>
  )
}

function ConnectBlock({ icon, title, cmd }: { icon: React.ReactNode; title: string; cmd: string }) {
  return (
    <div>
      <div className="flex items-center gap-1.5 text-xs font-medium text-muted mb-1.5">{icon}{title}</div>
      <div className="flex items-start gap-2">
        <code className="flex-1 mono text-xs bg-bg rounded-md px-3 py-2 break-all whitespace-pre-wrap">{cmd}</code>
        <CopyBtn text={cmd} />
      </div>
    </div>
  )
}

/** 워커가 도나 — 멈췄으면 까닭을 그대로 보인다. 바깥을 기다리는 동안은 박동만 늦으므로 1분을 넘을 때만 말한다. */
export function WorkerBadge({ w }: { w: SystemStatus['worker'] }) {
  const late = w.alive !== false && (w.beat_age_s ?? 0) > 60
  return (
    <>
      <OkBadge ok={w.alive !== false} on="도는 중" off="멈춤" />
      {(w.note || late) && <div className="mt-1.5 text-xs text-warning leading-snug">{w.note ?? `${Math.round(w.beat_age_s!)}초째 응답이 없습니다. 외부 잡의 답을 기다리는 중일 수 있습니다.`}</div>}
    </>
  )
}

export function SystemPage() {
  const status = useQuery({ queryKey: ['system', 'status'], queryFn: getStatus, refetchInterval: 3000 })
  const caps = useQuery({ queryKey: ['system', 'capabilities'], queryFn: getCapabilities })

  const s = status.data
  const c = caps.data
  const { user } = useAuth()

  return (
    <div>
      <PageHeader
        title="시스템 상태"
        desc="플랫폼 헬스 · 웹/MCP 기능 패리티 · Claude 연결 방법."
        actions={
          s && (
            <div className="flex items-center gap-2 text-xs text-muted">
              <Badge tone="default">{s.env}</Badge>
              <span className="mono">v{s.version}</span>
            </div>
          )
        }
      />

      {/* ---------- Health cards ---------- */}
      {status.isLoading ? (
        <div className="p-10 text-center"><Spinner /></div>
      ) : status.isError ? (
        <Card className="mb-6 border-danger">
          <CardBody className="text-sm text-danger whitespace-pre-line">상태를 불러오지 못했습니다: {errorMessage(status.error)}</CardBody>
        </Card>
      ) : s ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 mb-7">
          <StatCard
            icon={<Activity size={20} />}
            label={`API · :${s.api.port}`}
            badge={<OkBadge ok={s.api.ok} />}
          />
          <StatCard
            icon={<Database size={20} />}
            label="데이터베이스"
            badge={<OkBadge ok={s.database.ok} on="연결됨" off="끊김" />}
          />
          <StatCard
            icon={<Cpu size={20} />}
            label={`워커 · 동시 ${s.worker.concurrency}`}
            value={
              <span className="flex items-center gap-2 text-base">
                <span className="text-primary">{s.worker.running}</span><span className="text-muted text-xs font-normal">실행</span>
                <span className="text-muted">·</span>
                <span>{s.worker.queued}</span><span className="text-muted text-xs font-normal">대기</span>
              </span>
            }
            badge={<WorkerBadge w={s.worker} />}
          />
          <StatCard
            icon={<ListChecks size={20} />}
            label="오퍼레이션"
            value={s.operations}
          />
          <StatCard
            icon={<Box size={20} />}
            label="바이너리"
            value={<span className="mono text-xs text-muted block truncate" title={s.binary.path}>{s.binary.path || '—'}</span>}
            badge={<OkBadge ok={s.binary.present} on="존재" off="없음" />}
          />
          <StatCard
            icon={<Boxes size={20} />}
            label="gmsh"
            value={s.gmsh.note ? <span className="text-xs text-muted block truncate" title={s.gmsh.note}>{s.gmsh.note}</span> : undefined}
            badge={<OkBadge ok={s.gmsh.available} on="사용 가능" off="미설치" />}
          />
          <StatCard
            icon={s.rate_limit.enabled ? <ShieldCheck size={20} /> : <ShieldOff size={20} />}
            label="Rate limit"
            badge={<Badge tone={s.rate_limit.enabled ? 'succeeded' : 'default'}>{s.rate_limit.enabled ? '활성' : '비활성'}</Badge>}
          />
          <StatCard
            icon={s.signup.enabled ? <UserPlus size={20} /> : <UserX size={20} />}
            label="회원가입"
            badge={<Badge tone={s.signup.enabled ? 'succeeded' : 'default'}>{s.signup.enabled ? '허용' : '차단'}</Badge>}
          />
        </div>
      ) : null}

      {s && <PanelBoundary name="후처리 판 · 관측 이미지"><PostprocessCard s={s} /></PanelBoundary>}

      {/* ---------- 과제·개정 기능 스위치 ----------
          ★여기가 없으면 "켰는데 안 보인다" 를 `curl` 없이 확인할 방법이 없다. 포탈의 설정
          항목(dynaforge-ontology)이 "켜졌는지 여기서 보라" 고 가리키는 자리다.
          꺼짐은 **사유와 함께** 보인다 — 꺼짐과 고장을 같은 모양으로 만들지 않는다. */}
      {c?.ontology && (
        <Card className="mb-6">
          <CardHeader className="flex items-center justify-between">
            <span className="font-medium text-sm">과제·개정 (온톨로지)</span>
            <span className="flex items-center gap-2 text-xs text-muted">
              <OkBadge ok={c.ontology.enabled} on="켜짐" off="꺼짐" />
              <Badge tone="default">{c.ontology.source === 'option' ? '옵션이 정함' : '있는 것으로 정함'}</Badge>
            </span>
          </CardHeader>
          <CardBody className="space-y-2 text-sm">
            <div className={c.ontology.enabled ? 'text-muted' : 'text-warning'}>{c.ontology.reason}</div>
            {!!c.ontology.missing.length && (
              <div className="text-xs text-muted">
                비어 있는 설정 —{' '}
                {/* ★구분자를 글자로 넣는다 — 여백(mr-2)만으로는 복사·낭독에서 두 이름이
                    `KOORM_SP_CORE_URLKOORM_SP_CORE_TOKEN` 한 덩어리로 읽힌다(Playwright
                    접근성 스냅샷에서 실제로 그렇게 보였다). */}
                {c.ontology.missing.map((m, i) => (
                  <span key={m}>
                    {i > 0 && <span className="text-muted"> · </span>}
                    <span className="mono">{m}</span>
                  </span>
                ))}
                <span className="block mt-1">
                  DynaForge 박스 <span className="mono">platform/.env</span> 에 넣고{' '}
                  <span className="mono">./infra/scripts/start.sh</span> — 마이그레이션까지 같이 돕니다.
                  강제로 켜려면 <span className="mono">KOORM_ONTOLOGY=1</span>.
                </span>
              </div>
            )}
          </CardBody>
        </Card>
      )}

      {/* 받기 상태는 누구나(읽기 창구) — 받기 · 옮기기 단추와 사유 줄은 시스템 관리자에게만 */}
      {c?.ontology?.enabled && <PanelBoundary name="허브 받기"><OntologySyncCard admin={!!user?.is_system_admin} /></PanelBoundary>}

      {/* ---------- Parity matrix ---------- */}
      <Card className="mb-6">
        <CardHeader className="flex items-center justify-between">
          <span className="font-medium text-sm">웹 / MCP 기능 패리티</span>
          {c && (
            <span className="flex items-center gap-2 text-xs text-muted">
              <Badge tone="default">오퍼레이션 {c.operations}</Badge>
              <Badge tone="running">{c.mcp_tools != null ? `MCP 도구 ${c.mcp_tools}` : "MCP 도구"}</Badge>
            </span>
          )}
        </CardHeader>
        <CardBody className="p-0">
          {caps.isLoading ? (
            <div className="p-6 text-center"><Spinner /></div>
          ) : caps.isError ? (
            <div className="p-4 text-sm text-danger whitespace-pre-line">패리티 정보를 불러오지 못했습니다: {errorMessage(caps.error)}</div>
          ) : !c?.parity.length ? (
            <div className="p-6 text-sm text-muted text-center">패리티 정보가 없습니다.</div>
          ) : (
            <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-xs text-muted border-b border-border">
                <tr>
                  <th className="text-left p-3 font-medium">기능</th>
                  <th className="p-3 font-medium w-16 text-center">웹</th>
                  <th className="p-3 font-medium w-16 text-center">MCP</th>
                  <th className="text-left p-3 font-medium">비고</th>
                </tr>
              </thead>
              <tbody>
                {c.parity.map((r) => (
                  <tr key={r.feature} className="border-b border-border last:border-0">
                    <td className="p-3 font-medium">{r.feature}</td>
                    <td className="p-3 text-center"><MarkCell on={r.web} /></td>
                    <td className="p-3 text-center"><MarkCell on={r.mcp} /></td>
                    <td className="p-3 text-xs text-muted">{r.note ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
        </CardBody>
      </Card>

      {/* ---------- Claude connect ---------- */}
      <Card>
        <CardHeader className="flex items-center gap-1.5 font-medium text-sm">
          <Plug size={15} /> Claude 연결
        </CardHeader>
        <CardBody className="space-y-4">
          {caps.isLoading ? (
            <Spinner />
          ) : caps.isError ? (
            <div className="text-sm text-danger whitespace-pre-line">연결 정보를 불러오지 못했습니다: {errorMessage(caps.error)}</div>
          ) : c ? (
            <>
              {/* 공개 주소를 모르면 붙여넣을 명령이 없다 — 복사 버튼이 달린 코드 블록 대신
                  무엇을 설정해야 하는지 알린다(주소를 지어내지 않는다, 요청서 ④). */}
              {c.mcp_url ? (
                <ConnectBlock icon={<Terminal size={13} />} title="Claude Code" cmd={c.mcp_add_hint} />
              ) : (
                <div>
                  <div className="flex items-center gap-1.5 text-xs font-medium text-muted mb-1.5">
                    <Terminal size={13} />Claude Code
                  </div>
                  <div className="text-xs text-warning bg-bg rounded-md px-3 py-2">{c.mcp_add_hint}</div>
                </div>
              )}
              <ConnectBlock icon={<Monitor size={13} />} title="Claude Desktop" cmd={c.mcp_desktop_hint} />
              <p className="text-xs text-muted">
                연결 후 MCP 도구를 Claude에서 바로 사용할 수 있습니다.
                토큰 발급은 <span className="font-medium text-fg">MCP 토큰</span> 메뉴에서 진행하십시오.
              </p>
            </>
          ) : (
            <div className="text-sm text-muted">연결 정보를 불러오지 못했습니다.</div>
          )}
        </CardBody>
      </Card>
    </div>
  )
}

function MarkCell({ on }: { on: boolean }) {
  return (
    <span
      className={cn(
        'inline-flex h-6 w-6 items-center justify-center rounded-full',
        on ? 'bg-success/15 text-success' : 'bg-muted/10 text-muted',
      )}
      aria-label={on ? '지원' : '미지원'}
    >
      {on ? <Check size={14} /> : <X size={14} />}
    </span>
  )
}

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : '—')

/** 후처리 판 · 관측 이미지 — stcx 에 닿지 않고도 운영에서 어느 후처리 판 · SIF 가 도는지 본다(MCP system_status 의 같은 칸).
 *  남이 지은 글이라 서버가 한 줄 80자로 접어 준다. 같은 칸에 sha256 이 여럿이면 노드마다 SIF 사본이 다르다. */
function PostprocessCard({ s }: { s: SystemStatus }) {
  const days = s.postprocess_versions_window_days ?? 90
  const v = s.postprocess_versions
  const img = s.observed_images
  const imgTotal = s.observed_images_total
  const cut = (n: number | null | undefined, shown: number) => (n != null && n > shown ? <span className="text-warning"> — 전체 {n}줄 가운데 최근 {shown}줄입니다</span> : null)
  const imageRows: [string, string, ObservedImage[] | undefined, number | undefined][] = [
    ['post', '후처리 SIF(리포트를 만든 노드)', img?.post, imgTotal?.post],
    ['manifest_node_pre', '전처리 SIF(매니페스트 노드에 깔린 판 — 배포 상태이고 전처리가 쓴 판의 증거는 아닙니다)', img?.manifest_node_pre, imgTotal?.manifest_node_pre],
  ]
  return (
    <Card className="mb-6">
      <CardHeader className="flex items-center justify-between gap-2 flex-wrap">
        <h2 className="font-medium text-sm">후처리 판 · 관측 이미지</h2>
        <span className="text-xs text-muted">최근 {days}일 외부 잡으로 반입된 리포트 기준</span>
      </CardHeader>
      <CardBody className="space-y-4 text-xs">
        <div>
          <div className="text-muted mb-1">후처리 판{v ? cut(s.postprocess_versions_total, v.length) : null}</div>
          {v == null ? <div className="text-danger">세지 못했습니다(데이터베이스를 읽지 못했습니다).</div>
            : !v.length ? <div className="text-muted">그 기간에 판이 실린 외부 반입 리포트가 없습니다.</div>
            : (
              <table className="w-full">
                <thead className="text-muted"><tr className="border-b border-border text-left"><th className="py-1 pr-2">도구</th><th className="pr-2">어댑터</th><th className="pr-2">판</th><th className="pr-2 text-right">리포트</th><th>마지막</th></tr></thead>
                <tbody>{v.map((r, i) => (
                  <tr key={i} className="border-b border-border/50"><td className="py-1 pr-2">{r.name ?? '—'}</td><td className="pr-2">{r.adapter ?? '—'}</td>
                    <td className="pr-2 mono">{r.version}</td><td className="pr-2 text-right tabular-nums">{r.n}</td><td className="text-muted">{when(r.last_at)}</td></tr>
                ))}</tbody>
              </table>
            )}
        </div>
        {img == null ? <div className="text-danger">관측 이미지를 세지 못했습니다(데이터베이스를 읽지 못했습니다).</div> : imageRows.map(([k, title, rows, total]) => (
          <div key={k}>
            <div className="text-muted mb-1">{title}{rows ? cut(total, rows.length) : null}</div>
            {!rows?.length ? <div className="text-muted">그 기간에 관측된 것이 없습니다.</div> : (
              <table className="w-full">
                <thead className="text-muted"><tr className="border-b border-border text-left"><th className="py-1 pr-2">sha256</th><th className="pr-2">판</th>
                  {k === 'manifest_node_pre' && <th className="pr-2">KooRemapper 커밋</th>}<th className="pr-2 text-right">리포트</th><th className="pr-2 text-right">노드</th><th>마지막</th></tr></thead>
                <tbody>{rows.map((r, i) => (
                  <tr key={i} className="border-b border-border/50">
                    <td className="py-1 pr-2 mono" title={r.sha256 ?? ''}>{r.sha256 ? r.sha256.slice(0, 12) : '—'}</td><td className="pr-2">{r.version ?? '—'}</td>
                    {k === 'manifest_node_pre' && <td className="pr-2 mono">{r.kooremapper_commit ? r.kooremapper_commit.slice(0, 10) : '—'}</td>}
                    <td className="pr-2 text-right tabular-nums">{r.n}</td><td className="pr-2 text-right tabular-nums">{r.nodes}</td><td className="text-muted">{when(r.last_at)}</td>
                  </tr>
                ))}</tbody>
              </table>
            )}
            {new Set((rows ?? []).map((r) => r.sha256).filter(Boolean)).size > 1 && <div className="text-warning mt-1">sha256 이 여럿입니다 — 노드마다 SIF 사본이 다릅니다.</div>}
          </div>
        ))}
      </CardBody>
    </Card>
  )
}
