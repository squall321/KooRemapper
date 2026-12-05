// 과제 잇기 — 과거 리포트의 자유 문자열 과제를 정본 과제에 붙이는 계획(plan_task_links · 누구나 · 아무것도 쓰지 않는다)과 별칭 붙이기 · 떼기(confirm_task_alias · remove_task_alias · 시스템 관리자) · 붙는 것 적용(시스템 관리자 — MCP 도구 없는 REST, 사용자 결정 12-04)
import { useEffect, useId, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronRight, Link2, Unlink, X } from 'lucide-react'
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, FormField, Input, Select, Spinner } from '@/shared/ui/ui'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { ConfirmDialog } from '@/shared/components/ConfirmDialog'
import { errorMessage } from '@/shared/api/client'
import { listTasks } from '@/shared/api/endpoints'
import { useAuth } from '@/shared/auth/AuthContext'
import { fmtDate } from '@/shared/lib/cn'
import {
  VERDICT_LABEL, VERDICT_TONE, applyTaskLinks, confirmAlias, listAliases, removeAlias, taskLinksPlan, type PlanEntry, type PlanVerdict,
} from './api'

const PAGE = 50

export function TaskLinksPanel() {
  const { user } = useAuth()
  const admin = !!user?.is_system_admin
  const [sp, setSp] = useSearchParams()
  const verdict = (['links', 'proposal', 'unmatched'].includes(sp.get('v') ?? '') ? sp.get('v') : '') as PlanVerdict | ''
  const q = sp.get('q') ?? ''
  const offset = Math.max(0, Number(sp.get('offset')) || 0)
  const set = (patch: Record<string, string | number | null>) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === '' || (k === 'offset' && v === 0)) next.delete(k)
      else next.set(k, String(v))
    }
    if (!('offset' in patch)) next.delete('offset')
    setSp(next, { replace: true })
  }
  const [text, setText] = useState(q)
  useEffect(() => { setText(q) }, [q])
  useEffect(() => {
    if (text === q) return
    const t = setTimeout(() => set({ q: text.trim() }), 300)
    return () => clearTimeout(t)
  }, [text]) // eslint-disable-line react-hooks/exhaustive-deps

  const plan = useQuery({ queryKey: ['task-links-plan'], queryFn: taskLinksPlan })
  const rows = useMemo(() => (plan.data?.plan ?? []).filter((e) => (!verdict || e.verdict === verdict)
    && (!q || e.free.toLowerCase().includes(q.toLowerCase()))), [plan.data, verdict, q])
  const page = rows.slice(offset, offset + PAGE)
  const c = plan.data?.counts

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="space-y-1">
          <h2 className="text-sm font-medium">과거 리포트의 과제 잇기 계획</h2>
          <p className="text-xs text-muted">
            리포트에 적힌 과제 이름(자유 문자열)마다 정본 과제에 붙는지 봅니다 — 계획일 뿐 아무것도 쓰지 않습니다. 「붙음」 은 허브 받기 뒤 · 리포트 반입 뒤
            스스로 이어지므로 대개 이미 이어져 있습니다. 짐작으로 붙이지 않습니다 — 후보와 근거를 보고 사람이 별칭을 붙입니다.
          </p>
          {plan.data && (
            <p className="text-xs">{plan.data.scope === 'readable'
              ? <span className="text-warning">읽을 수 있는 리포트(내 것 · 같은 그룹 · 낸 자동 실행)만 센 계획입니다 — 전사 수가 아닙니다.</span>
              : <span className="text-muted">모든 리포트를 센 계획입니다(시스템 관리자).</span>}</p>
          )}
        </CardHeader>
        <CardBody className="space-y-3">
          {c && (
            <dl className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
              <div><dt className="inline text-muted">리포트 </dt><dd className="inline tabular-nums">{c.reports}</dd></div>
              <div><dt className="inline text-muted">과제 이름조차 없는 리포트 </dt><dd className="inline tabular-nums">{c.reports_without_a_name}</dd></div>
              <div><dt className="inline text-muted">자유 문자열 </dt><dd className="inline tabular-nums">{c.strings}</dd></div>
              <div><dt className="inline text-success">붙음 </dt><dd className="inline tabular-nums">{c.links}</dd></div>
              <div><dt className="inline text-primary">후보 있음 </dt><dd className="inline tabular-nums">{c.proposal}</dd></div>
              <div><dt className="inline text-danger">못 붙임 </dt><dd className="inline tabular-nums">{c.unmatched}</dd></div>
              <div><dt className="inline text-muted">사람이 끊은 리포트 </dt><dd className="inline tabular-nums">{c.unlinked}</dd></div>
              {c.kept_merged != null && <div title="붙는 것인데 이어진 판의 과제를 허브가 합쳤거나 옮겨 그대로 둘 리포트"><dt className="inline text-muted">그대로 둘 리포트 </dt><dd className="inline tabular-nums">{c.kept_merged}</dd></div>}
            </dl>
          )}
          {admin && c && <ApplyLinks links={c.links} />}
          <div className="flex flex-wrap items-end gap-3">
            <FormField label="자유 문자열 찾기" className="w-64 max-w-full">
              <Input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="과제 이름 일부" />
            </FormField>
            <FormField label="판정" className="w-40">
              <Select value={verdict} onChange={(e) => set({ v: e.target.value })}>
                <option value="">모두</option>
                {(['links', 'proposal', 'unmatched'] as const).map((v) => <option key={v} value={v}>{VERDICT_LABEL[v]}</option>)}
              </Select>
            </FormField>
            {(verdict || q) && <Button variant="ghost" onClick={() => { setText(''); set({ v: null, q: null }) }}><X size={14} aria-hidden /> 거르기 지우기</Button>}
            {plan.data && <Pagination className="flex items-center gap-2 ml-auto" offset={offset} limit={PAGE} count={page.length} total={rows.length} onChange={(o) => set({ offset: o })} />}
          </div>
        </CardBody>
        <div className="border-t border-border">
          {plan.isLoading ? <div className="p-6 text-center"><Spinner /></div>
            : plan.isError ? <QueryError className="m-3" error={plan.error} onRetry={() => plan.refetch()} what="잇기 계획을 불러오지 못했습니다" />
            : !page.length ? <EmptyState title={verdict || q ? '걸리는 자유 문자열이 없습니다' : '과제 이름이 적힌 리포트가 없습니다'} />
            : <ul className="divide-y divide-border">{page.map((e) => <PlanRow key={e.free} e={e} admin={admin} />)}</ul>}
        </div>
      </Card>
      {admin ? <AliasesCard /> : (
        <p className="text-xs text-muted">별칭 붙이기 · 떼기는 시스템 관리자가 합니다(MCP confirm_task_alias · remove_task_alias 와 같은 권한). 후보를 골랐으면 관리자에게 자유 문자열과 과제를 알리십시오.</p>
      )}
    </div>
  )
}

/** 붙는 것 적용 — 계획의 「붙음」 을 지금 잇는다(시스템 관리자 · POST /ontology/task-links/apply). MCP 도구가 없는 화면 단추다 — 계획 2절
 *  「화면이 MCP 보다 넓히지 않는다」 의 예외로 사용자가 골랐다(12-04). 받기 뒤 자동 잇기와 같은 길이라 대개 「이미」 로 센다 */
function ApplyLinks({ links }: { links: number }) {
  const qc = useQueryClient()
  const [asking, setAsking] = useState(false)
  const apply = useMutation({
    mutationFn: applyTaskLinks,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['task-links-plan'] }),
  })
  const r = apply.data
  return (
    <div className="rounded border border-border p-2 space-y-1.5 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" disabled={apply.isPending} onClick={() => setAsking(true)}>
          {apply.isPending ? <Spinner /> : <Link2 size={13} aria-hidden />} 붙는 것 적용
        </Button>
        <span className="text-muted">시스템 관리자 — 계획의 「붙음」 {links}개를 지금 잇습니다(받기 뒤 자동 잇기와 같은 길). 후보 · 못 붙임은 건드리지 않습니다.</span>
      </div>
      {r && (
        <div role="status" className="text-success">
          적용했습니다 — 자유 문자열 {r.strings}개 · 이음 {r.linked} · 이미 이어짐 {r.already} · 사람이 확정해 그대로 {r.kept_manual} · 합친 과제라 그대로 {r.kept_merged}
          {' '}· 끊은 리포트 건너뜀 {r.skipped_unlinked} · 개정 코드 없음 {r.skipped_no_code}{r.refused.length ? ` · 거절 ${r.refused.length}` : ''}(리포트 수)
        </div>
      )}
      {apply.isError && <QueryError error={apply.error} what="붙는 것을 적용하지 못했습니다" />}
      <ConfirmDialog open={asking} title="붙는 것 적용" confirmLabel="적용"
                     message={`계획의 「붙음」 자유 문자열 ${links}개의 리포트를 정본 과제의 개정에 잇습니다. 사람이 끊은 리포트는 건너뛰고, 손으로 확정한 리포트 · 허브가 합친 과제의 리포트는 옮기지 않습니다. 계속하시겠습니까?`}
                     onConfirm={() => { setAsking(false); apply.mutate() }} onCancel={() => setAsking(false)} />
    </div>
  )
}

function PlanRow({ e, admin }: { e: PlanEntry; admin: boolean }) {
  const [open, setOpen] = useState(false)
  const [binding, setBinding] = useState(false)
  return (
    <li className="px-4 py-2 text-sm">
      <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
        <button type="button" className="flex items-center gap-1 text-left min-w-[14rem] flex-1" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          <ChevronRight size={14} className={open ? 'rotate-90 transition' : 'transition'} aria-hidden />
          <span className="font-medium break-all">{e.free}</span>
        </button>
        <Badge tone={VERDICT_TONE[e.verdict]}>{VERDICT_LABEL[e.verdict]}</Badge>
        {e.ambiguous && <Badge tone="canceled" title="글자 그대로 맞는 과제가 둘 이상입니다 — 잇지 않고 사람이 고릅니다">엇갈림</Badge>}
        <span className="text-xs text-muted">리포트 {e.n_reports}{e.codes.length ? ` · ${e.codes.join(', ')}` : ''}{e.unlinked.length ? ` · 끊은 리포트 ${e.unlinked.length}` : ''}</span>
        {e.task_key && <span className="text-xs">→ <span className="mono">{e.task_key}</span>{e.how && <span className="text-muted">({e.how})</span>}</span>}
        {admin && e.verdict !== 'links' && (
          <Button size="sm" variant="outline" onClick={() => setBinding((b) => !b)} aria-expanded={binding}>
            <Link2 size={13} aria-hidden /> 별칭 붙이기
          </Button>
        )}
      </div>
      {e.alias_missing && <div className="mt-1 text-xs text-warning">사람이 붙인 별칭의 과제 「{e.alias_missing}」 가 거울에 없어 잇지 않았습니다 — 떼고 맞는 과제에 다시 붙이십시오.</div>}
      {!!e.candidates?.length && (
        <ul className="mt-1 ml-5 text-xs space-y-0.5">
          {e.candidates.map((c) => <li key={c.key}><span className="mono">{c.key}</span>{c.label && c.label !== c.key && <span> {c.label}</span>}<span className="text-muted"> — {c.why}</span></li>)}
        </ul>
      )}
      {open && (
        <ul className="mt-1 ml-5 text-xs flex flex-wrap gap-x-3 gap-y-0.5">
          {e.reports.map((rid) => <li key={rid}><Link to={`/reports/${rid}`} className="text-primary hover:underline mono">{rid}</Link>{e.unlinked.includes(rid) && <span className="text-muted">(끊음)</span>}</li>)}
        </ul>
      )}
      {binding && <BindForm alias={e.free} keys={(e.candidates ?? []).map((c) => c.key)} onDone={() => setBinding(false)} />}
    </li>
  )
}

/** 별칭 붙이기 — 과제는 후보 또는 과제 거울에서 찾아 고른다(과제코드가 아니라 과제명 key — 서버가 풀지 않고 글자 그대로 적는다) */
function BindForm({ alias, keys, onDone }: { alias: string; keys: string[]; onDone?: () => void }) {
  const qc = useQueryClient()
  const [a, setA] = useState(alias)
  const [key, setKey] = useState(keys[0] ?? '')
  const [note, setNote] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [look, setLook] = useState('')
  useEffect(() => { const t = setTimeout(() => setLook(key.trim()), 300); return () => clearTimeout(t) }, [key])
  const tasks = useQuery({ queryKey: ['tasks-pick', look], queryFn: () => listTasks(look, 20), enabled: look.length >= 1 })
  const listId = useId()
  const save = useMutation({
    mutationFn: () => confirmAlias(a.trim(), key.trim(), note),
    onSuccess: (r) => {
      setErr(null)
      setMsg(`「${r.alias}」 → ${r.key} 별칭을 붙였습니다 — 다음 자동 잇기부터 이어집니다.`)
      qc.invalidateQueries({ queryKey: ['task-links-plan'] })
      qc.invalidateQueries({ queryKey: ['ontology-aliases'] })
      if (onDone) setTimeout(onDone, 1500)
    },
    onError: (e) => { setMsg(null); setErr(errorMessage(e)) },
  })
  return (
    <div className="mt-2 ml-5 rounded border border-border p-3 space-y-2 text-xs" role="group" aria-label={`「${alias || '새 별칭'}」 별칭 붙이기`}>
      <div className="flex flex-wrap gap-3 items-end">
        <FormField label="자유 문자열" className="w-64 max-w-full"><Input value={a} onChange={(ev) => setA(ev.target.value)} maxLength={500} /></FormField>
        <FormField label="가리킬 과제(과제명 key)" className="w-64 max-w-full">
          <Input value={key} onChange={(ev) => setKey(ev.target.value)} list={listId} maxLength={300} className="mono" />
        </FormField>
        <datalist id={listId}>
          {keys.map((k) => <option key={`c-${k}`} value={k}>후보</option>)}
          {(tasks.data?.items ?? []).filter((t) => !keys.includes(t.key)).map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
        </datalist>
        <FormField label="근거 메모(선택)" className="w-64 max-w-full"><Input value={note} onChange={(ev) => setNote(ev.target.value)} maxLength={2000} /></FormField>
        <Button size="sm" variant="primary" disabled={!a.trim() || !key.trim() || save.isPending} onClick={() => save.mutate()}>
          {save.isPending ? <Spinner /> : <Link2 size={13} aria-hidden />} 붙이기
        </Button>
      </div>
      <p className="text-muted">한 문자열은 한 과제만 가리킵니다 — 다른 과제에 붙어 있으면 먼저 떼십시오. 이미 이어진 리포트의 판은 그대로입니다.</p>
      {msg && <div role="status" className="text-success">{msg}</div>}
      {err && <div role="alert" className="text-danger whitespace-pre-wrap">{err}</div>}
    </div>
  )
}

/** 붙여 둔 별칭 — 찾기 · 떼기(확인 창) · 새로 붙이기. 시스템 관리자만(GET · POST · DELETE /ontology/aliases 가 관리자 라우터다) */
function AliasesCard() {
  const qc = useQueryClient()
  const aliases = useQuery({ queryKey: ['ontology-aliases'], queryFn: listAliases })
  const [text, setText] = useState('')
  const [adding, setAdding] = useState(false)
  const [drop, setDrop] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const remove = useMutation({
    mutationFn: (a: string) => removeAlias(a),
    onSuccess: (r) => {
      setErr(null)
      setMsg(`「${r.alias}」 별칭을 뗐습니다(가리키던 과제 ${r.was}) — 이미 이어진 리포트의 판은 그대로입니다.`)
      qc.invalidateQueries({ queryKey: ['ontology-aliases'] })
      qc.invalidateQueries({ queryKey: ['task-links-plan'] })
    },
    onError: (e) => { setMsg(null); setErr(errorMessage(e)) },
  })
  const rows = (aliases.data ?? []).filter((a) => !text || `${a.alias} ${a.key}`.toLowerCase().includes(text.toLowerCase()))
  return (
    <Card>
      <CardHeader className="flex items-center justify-between gap-2 flex-wrap">
        <h2 className="text-sm font-medium">별칭(시스템 관리자) {aliases.data ? `${aliases.data.length}개` : ''}</h2>
        <div className="flex items-center gap-2">
          <Input type="search" className="h-8 w-48 text-xs" value={text} onChange={(e) => setText(e.target.value)} placeholder="별칭 · 과제 찾기" aria-label="별칭 찾기" />
          <Button size="sm" variant="outline" onClick={() => setAdding((v) => !v)} aria-expanded={adding}><Link2 size={13} aria-hidden /> 새 별칭</Button>
        </div>
      </CardHeader>
      <CardBody className="p-0">
        {adding && <div className="px-4 pb-3"><BindForm alias="" keys={[]} /></div>}
        {msg && <div role="status" className="px-4 py-2 text-xs text-success">{msg}</div>}
        {err && <div role="alert" className="px-4 py-2 text-xs text-danger whitespace-pre-wrap">{err}</div>}
        {aliases.isLoading ? <div className="p-6 text-center"><Spinner /></div>
          : aliases.isError ? <QueryError className="m-3" error={aliases.error} onRetry={() => aliases.refetch()} what="별칭을 불러오지 못했습니다" />
          : !rows.length ? <EmptyState title={text ? '걸리는 별칭이 없습니다' : '붙인 별칭이 없습니다'} />
          : (
            <table className="w-full text-xs">
              <thead className="text-muted"><tr className="border-b border-border text-left"><th className="py-1.5 px-4">자유 문자열</th><th className="pr-2">과제</th><th className="pr-2">붙인 사람 · 때</th><th className="pr-2">메모</th><th /></tr></thead>
              <tbody>{rows.map((a) => (
                <tr key={a.alias} className="border-b border-border/50">
                  <td className="py-1.5 px-4 break-all">{a.alias}</td><td className="pr-2 mono">{a.key}</td>
                  <td className="pr-2 text-muted">{a.confirmed_by || '—'} · {fmtDate(a.confirmed_at)}</td><td className="pr-2 text-muted">{a.note || '—'}</td>
                  <td className="pr-4 text-right"><Button size="sm" variant="ghost" onClick={() => setDrop(a.alias)} aria-label={`별칭 ${a.alias} 떼기`}><Unlink size={13} aria-hidden /> 떼기</Button></td>
                </tr>
              ))}</tbody>
            </table>
          )}
      </CardBody>
      <ConfirmDialog open={!!drop} danger title="별칭 떼기" confirmLabel="떼기"
                     message={`「${drop}」 별칭을 뗍니다. 이미 이어진 리포트의 판은 그대로이고, 다음 자동 잇기부터 이 이름으로는 잇지 않습니다.`}
                     onConfirm={() => { if (drop) remove.mutate(drop); setDrop(null) }} onCancel={() => setDrop(null)} />
    </Card>
  )
}
