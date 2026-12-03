// 전체 작업 목록 자리 — 세션을 건너 내가 낸 작업을 최신순으로 본다
import { ComingSoon } from '@/shared/components/ComingSoon'

export function JobsPage() {
  return <ComingSoon title="작업 목록" what="세션을 건너 내가 낸 작업을 최신순으로 보는 화면입니다." now={[{ to: '/sessions', label: '세션' }]} />
}
