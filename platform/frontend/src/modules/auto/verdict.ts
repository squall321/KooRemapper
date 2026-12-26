// 자동 파이프라인의 판정을 한 문장으로 — 기준마다 얼마나 찼나와 몇 개를 넘었나
import { sig } from '@/shared/lib/quantity'
import type { AutoMetric } from './api'

/** 기준에 얼마나 찼나(값 ÷ 기준) — 기준이 없으면 null */
export const filled = (m: AutoMetric): number | null => (m.limit ? m.value / m.limit : null)
export const pct = (v: number) => `${sig(v * 100)}%`
/** 판정의 한 문장 — 몇 개를 재어 몇 개가 넘었고 가장 많이 찬 것이 무엇인지 */
export function verdictLine(verdict: string, metrics: AutoMetric[]): string {
  const judged = metrics.filter((m) => filled(m) != null).sort((x, y) => filled(y)! - filled(x)!)
  if (!judged.length) return '기준과 견준 수치가 없습니다.'
  const over = judged.filter((m) => m.verdict === 'fail'), top = judged[0]
  const what = `${top.label} ${sig(top.value)} ${top.unit}(기준 ${sig(top.limit)}의 ${pct(filled(top)!)})`
  return over.length ? `잰 기준 ${judged.length}개 가운데 ${over.length}개를 넘었습니다. 가장 많이 넘은 것은 ${what}입니다.`
    : `잰 기준 ${judged.length}개를 ${verdict === 'pass' ? '모두 지켰습니다' : '넘지 않았지만 재지 못한 기준이 있습니다'}. 가장 많이 찬 것은 ${what}입니다.`
}
