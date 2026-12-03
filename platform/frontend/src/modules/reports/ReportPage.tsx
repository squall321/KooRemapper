// 리포트 하나의 화면 — 요약과 분석 탭을 주소(?tab=)와 함께 연다
import { ComingSoon } from '@/shared/components/ComingSoon'

export function ReportPage() {
  return <ComingSoon title="리포트" what="리포트 하나의 요약과 분석 탭을 보는 화면입니다." now={[{ to: '/sessions', label: '세션' }]} />
}
