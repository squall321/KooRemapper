// 작업 하나의 화면 — 상태 · 인자 · 걸린 시간 · 산출 · 로그 · 클러스터 상태 · 다시 돌리기
import { ComingSoon } from '@/shared/components/ComingSoon'

export function JobPage() {
  return <ComingSoon title="작업" what="작업 하나의 상태 · 인자 · 산출 · 로그를 보는 화면입니다." now={[{ to: '/sessions', label: '세션' }]} />
}
