// 캠페인 개요 탭 — 설명 칸 · 런 수(상태별 · 리포트 가진 수) · 다음 할 일, 고치기(PATCH — 바뀐 칸만) · 지우기(확인 — 리포트는 남는다)
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Pencil, Trash2 } from 'lucide-react'
import { Button, Spinner } from '@/shared/ui/ui'
import { Modal } from '@/shared/components/Modal'
import { ConfirmDialog } from '@/shared/components/ConfirmDialog'
import { QueryError } from '@/shared/components/QueryError'
import { fmtDate } from '@/shared/lib/cn'
import { conflictCampaignId, deleteCampaign, RUN_STATES, THRESHOLD_INFO, THRESHOLD_KEYS, updateCampaign, type Campaign } from './api'
import { CampaignFieldsForm } from './CampaignFieldsForm'
import { RUN_STATE_LABEL } from './labels'
import { Section, StateBadge } from './parts'

export function OverviewTab({ campaign: c, onTab }: { campaign: Campaign; onTab: (t: string) => void }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [editing, setEditing] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [done, setDone] = useState<string | null>(null)
  const del = useMutation({
    mutationFn: () => deleteCampaign(c.campaign_id),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['campaigns'] })
      qc.invalidateQueries({ queryKey: ['auto-campaigns'] })
      qc.removeQueries({ queryKey: ['campaign', c.campaign_id] })
      navigate('/campaigns', { replace: true, state: { deleted: r.name } })
    },
  })
  const n = c.counts
  const fields: Array<[string, string | number | null | undefined]> = [
    ['과제', c.project], ['개발 단계', c.dev_rev], ['해석 방법', c.analysis_method], ['해석 대상', c.analysis_target],
    ['DOE 전략', c.doe_strategy], ['두께 축', c.thickness_axis], ['낙하 높이(mm)', c.drop_height_mm], ['지속 시간(ms)', c.duration_ms],
    ['충격자', c.impactor ? [c.impactor.mass_g != null && `${c.impactor.mass_g} g`, c.impactor.height_mm != null && `${c.impactor.height_mm} mm`,
      c.impactor.ke_mj != null && `${c.impactor.ke_mj} mJ`].filter(Boolean).join(' · ') : null],
    ['만든 때', fmtDate(c.created_at)],
  ]
  const next = !n?.listed ? { tab: 'intake', text: '런 목록(매니페스트)을 올립니다 — 무엇이 올 것인가를 먼저 적습니다' }
    : n.pending > 0 ? { tab: 'intake', text: `기다리는 런 ${n.pending}개 — 런마다 리포트를 반입합니다` }
    : { tab: 'analysis', text: '모든 런이 리포트를 받았습니다 — 건강을 보고 각도 분석으로' }

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Section title="설명" right={
        <div className="flex gap-1">
          <Button size="sm" variant="outline" onClick={() => setEditing(true)}><Pencil size={13} aria-hidden /> 고치기</Button>
          <Button size="sm" variant="ghost" className="text-danger" onClick={() => setDeleting(true)}><Trash2 size={13} aria-hidden /> 지우기</Button>
        </div>
      }>
        {done && <div role="status" className="text-xs text-success">{done}</div>}
        <dl className="grid grid-cols-[8rem_1fr] gap-x-3 gap-y-1.5 text-sm">
          {fields.map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="text-xs text-muted pt-0.5">{k}</dt>
              <dd className="min-w-0 break-words">{v == null || v === '' ? <span className="text-muted">—</span> : v}</dd>
            </div>
          ))}
        </dl>
        {del.isError && <QueryError error={del.error} what="캠페인을 지우지 못했습니다" />}
      </Section>

      <div className="space-y-4">
        <Section title="런과 반입" right={<Button size="sm" variant="ghost" onClick={() => onTab('intake')}>반입 탭 <ArrowRight size={13} aria-hidden /></Button>}>
          {n ? (
            <>
              <div className="flex flex-wrap gap-3 text-sm" aria-label="런 수">
                <span>목록 <b className="tabular-nums">{n.listed}</b></span>
                {RUN_STATES.map((s) => (
                  <span key={s} className="inline-flex items-center gap-1"><StateBadge state={s} /> <b className="tabular-nums">{n[s]}</b></span>
                ))}
                <span>리포트 가진 런 <b className="tabular-nums">{n.with_report}</b></span>
              </div>
              <p className="text-[11px] text-muted">목록 = {RUN_STATES.map((s) => RUN_STATE_LABEL[s]).join(' + ')}. 「거절」 은 마지막 시도의 결과라 리포트를 가진 채 거절된 런도 있습니다.</p>
            </>
          ) : <Spinner />}
          <div className="rounded border border-primary/40 bg-primary/5 px-3 py-2 text-xs flex items-center gap-2">
            <span className="flex-1">다음 — {next.text}</span>
            <Button size="sm" variant="outline" onClick={() => onTab(next.tab)}>열기</Button>
          </div>
        </Section>
        <Section title="판정 기준" right={<Button size="sm" variant="ghost" onClick={() => onTab('settings')}>설정 탭 <ArrowRight size={13} aria-hidden /></Button>}>
          <div className="text-xs space-y-1">
            <div>
              <span className="text-muted">건강 문턱 </span>
              {c.health_thresholds.changed.length
                ? c.health_thresholds.changed.map((k) => `${THRESHOLD_INFO[k].label} ${c.health_thresholds.values[k]}`).join(' · ')
                : '모두 기본값'}
              <span className="text-muted mono"> ({c.health_thresholds.ref})</span>
            </div>
            <div>
              <span className="text-muted">필수 추출 </span>
              {c.required_extractions?.length
                ? c.required_extractions.map((r) => `${r.field}${r.parts ? `(파트 ${r.parts.join(',')})` : ''}`).join(' · ')
                : <span className="text-warning">없음 — 모든 런의 d3plot 삭제가 보류됩니다</span>}
            </div>
            <div className="text-muted">기본 문턱 — {THRESHOLD_KEYS.map((k) => `${THRESHOLD_INFO[k].label} ${c.health_thresholds.defaults[k]}`).join(' · ')}</div>
          </div>
          <Link to={`/auto?campaign=${c.campaign_id}`} className="text-xs text-primary hover:underline">이 캠페인의 기준값으로 자동 파이프라인 판정 →</Link>
        </Section>
      </div>

      <EditDialog open={editing} campaign={c} onClose={() => setEditing(false)} onDone={(msg) => { setEditing(false); setDone(msg) }} />
      <ConfirmDialog
        open={deleting}
        danger
        title="캠페인 지우기"
        message={`「${c.name}」 캠페인을 지웁니다. 되돌릴 수 없습니다.\n런 목록 · 부품 무리 · 기준값 · 자리가 함께 지워집니다.\n런에 묶였던 리포트 · 세션 · 파일은 그대로 남고(캠페인 밖 리포트가 됩니다), 이 캠페인을 담은 보고서용 묶음의 판도 남습니다.`}
        confirmLabel="지우기"
        onCancel={() => setDeleting(false)}
        onConfirm={() => { setDeleting(false); del.mutate() }}
      />
    </div>
  )
}

function EditDialog({ open, campaign, onClose, onDone }: { open: boolean; campaign: Campaign; onClose: () => void; onDone: (msg: string) => void }) {
  const qc = useQueryClient()
  const [errors, setErrors] = useState<string[]>([])
  const save = useMutation({
    mutationFn: (body: Parameters<typeof updateCampaign>[1]) => updateCampaign(campaign.campaign_id, body),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ['campaign', campaign.campaign_id] })
      qc.invalidateQueries({ queryKey: ['campaigns'] })
      qc.invalidateQueries({ queryKey: ['auto-campaigns'] })
      onDone(r.changed.length ? `고쳤습니다 — ${r.changed.join(', ')}` : '바뀐 칸이 없습니다')
    },
  })
  const dup = conflictCampaignId(save.error)
  const close = () => { save.reset(); setErrors([]); onClose() }
  return (
    <Modal open={open} onClose={close} title="캠페인 고치기" className="max-w-2xl">
      <CampaignFieldsForm id="campaign-edit" initial={campaign} onSubmit={({ body, errors: errs }) => {
        setErrors(errs)
        if (errs.length) return
        if (!Object.keys(body).length) { setErrors(['바뀐 칸이 없습니다']); return }
        save.mutate(body)
      }}>
        {errors.length > 0 && <ul role="alert" className="list-disc pl-5 text-xs text-danger">{errors.map((e) => <li key={e}>{e}</li>)}</ul>}
        {save.isError && (dup
          ? <div role="alert" className="text-xs text-danger">같은 이름의 캠페인이 이미 있습니다 — <Link className="underline" to={`/campaigns/${dup}`} onClick={close}>그 캠페인</Link></div>
          : <QueryError error={save.error} what="고치지 못했습니다" />)}
        <div className="flex justify-end gap-2 pt-1">
          <Button type="button" variant="ghost" onClick={close}>취소</Button>
          <Button type="submit" variant="primary" disabled={save.isPending}>{save.isPending ? <Spinner /> : null} 저장</Button>
        </div>
      </CampaignFieldsForm>
    </Modal>
  )
}
