// 길잡이 — 대표 업무를 콘솔 화면의 차례로 보인다
import { ComingSoon } from '@/shared/components/ComingSoon'

export function GuidePage() {
  return <ComingSoon title="길잡이" what="대표 업무를 콘솔 화면의 차례로 안내합니다." now={[{ to: '/sessions', label: '세션' }]} />
}
