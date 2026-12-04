// op 편집기의 API — 인자 미리 검사(POST /operations/{op}/validate · 잡 생성과 같은 서버 검사)
import { api, unwrap } from '@/shared/api/client'

export interface ValidateResult { operation: string; valid: boolean; errors: string[] }

export async function validateOperation(op: string, args: Record<string, unknown>, signal?: AbortSignal): Promise<ValidateResult> {
  const { data } = await api.post(`/operations/${encodeURIComponent(op)}/validate`, { args }, { signal })
  return unwrap<ValidateResult>(data)
}
