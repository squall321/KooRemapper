// 목록에 싣는 덱의 한 줄 요지 — 서버가 센 brief 를 글로
import type { SessionSummary } from '@/shared/api/types'
import { fmtCount, fmtMass } from '@/shared/lib/quantity'

/** 「파트 24 · 182 g」 — 덱이 없으면 파일 수로. */
export function briefLine(s: SessionSummary): string {
  const parts = s.brief?.parts ?? s.main_deck?.parts
  const out = [parts != null ? `파트 ${fmtCount(parts)}` : null, s.brief?.mass_g != null ? fmtMass(s.brief.mass_g) : null].filter(Boolean)
  if (out.length) return out.join(' · ')
  const n = s.file_count ?? 0
  return n ? `파일 ${fmtCount(n)}개` : '빈 세션'
}
