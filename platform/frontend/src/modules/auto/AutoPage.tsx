// 자동 파이프라인 자리 — 다음 판에서 프로파일 → 확인 → 제출 → 상태 → 판정 화면이 들어온다(지금은 「준비 중」)
import { ComingSoon } from '@/shared/components/ComingSoon'

export function AutoPage() {
  return (
    <ComingSoon
      title="자동 파이프라인"
      what="허브 과제 · 개발 단계가 붙은 세션의 바뀐 덱을 정해진 프로파일로 검사하고 해석을 내는 흐름(프로파일 → 확인 → 제출 → 상태 → 판정)이 이 자리에 들어옵니다."
      now={[{ to: '/sessions', label: '세션 — 과제 · 개발 단계 정하기' }, { to: '/guide', label: '길잡이' }]}
    />
  )
}
