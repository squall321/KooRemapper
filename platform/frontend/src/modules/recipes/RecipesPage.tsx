// 레시피 자리 — 다음 판에서 찾기 · 보기 · 돌리기 · 평가 화면이 들어온다(지금은 「준비 중」)
import { ComingSoon } from '@/shared/components/ComingSoon'

export function RecipesPage() {
  return (
    <ComingSoon
      title="레시피"
      what="빌드 없이 쌓는 분석 함수(레시피)를 찾고 · 보고 · 세션에서 돌리고 · 평가하는 화면이 이 자리에 들어옵니다."
      now={[{ to: '/operations', label: '오퍼레이션 목록' }, { to: '/guide', label: '길잡이' }]}
    />
  )
}
