// 캠페인 작업대 자리 — 다음 판에서 목록 · 반입 상태 · 각도 분석 · 비교 화면이 들어온다(지금은 「준비 중」)
import { ComingSoon } from '@/shared/components/ComingSoon'

export function CampaignsPage() {
  return (
    <ComingSoon
      title="캠페인"
      what="여러 런(각도 · 위치)을 묶은 캠페인의 목록 · 반입 상태 · 건강 · 각도 표와 통계 · 구면 지도 · 비교가 이 자리에 들어옵니다."
      now={[{ to: '/sessions', label: '세션에서 리포트 보기' }, { to: '/guide', label: '길잡이' }]}
    />
  )
}
