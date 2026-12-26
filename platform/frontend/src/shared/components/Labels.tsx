// 상태 · 종류 · 심각도 배지 — 한글 이름을 보이고 원래 코드값은 툴팁으로 남긴다
import { Badge } from '@/shared/ui/ui'
import {
  CONFIG_STYLE_LABEL, FILE_KIND_LABEL, INVOCATION_LABEL, JOB_STATUS_LABEL, SEVERITY_LABEL, SEVERITY_TONE, label,
} from '@/shared/lib/labels'

export function JobStatusBadge({ status }: { status: string }) {
  return <Badge tone={status} title={status} className="shrink-0 whitespace-nowrap">{label(JOB_STATUS_LABEL, status)}</Badge>
}

export function FileKindBadge({ kind }: { kind: string }) {
  return <Badge tone={kind === 'output' ? 'succeeded' : 'default'} title={kind}>{label(FILE_KIND_LABEL, kind)}</Badge>
}

export function SeverityBadge({ severity }: { severity: string }) {
  return <Badge tone={SEVERITY_TONE[severity] ?? 'default'} title={severity} className="shrink-0 whitespace-nowrap">{label(SEVERITY_LABEL, severity)}</Badge>
}

export function InvocationBadges({ invocation, configStyle }: { invocation: string; configStyle?: string | null }) {
  return (
    <>
      <Badge title={`invocation: ${invocation}`}>{label(INVOCATION_LABEL, invocation)}</Badge>
      {configStyle && <Badge title={`config_style: ${configStyle}`}>{label(CONFIG_STYLE_LABEL, configStyle)}</Badge>}
    </>
  )
}
