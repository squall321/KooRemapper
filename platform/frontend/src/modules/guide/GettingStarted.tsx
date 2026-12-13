// 처음 쓰는 사람의 세 걸음 — 세션 만들기 → 덱 올리기 → 오퍼레이션 실행 · 결과 받기(리포트 판독은 리포트 올리기). 대시보드와 길잡이가 함께 쓴다
import { Link } from 'react-router-dom'
import { Compass, FileBarChart, FolderPlus, Play, Upload } from 'lucide-react'
import { Card, CardBody, CardHeader } from '@/shared/ui/ui'

const STEPS = [
  { icon: FolderPlus, title: '세션 만들기', text: '덱과 결과를 묶는 작업 단위입니다. 같은 그룹 공개로 시작합니다.', to: '/sessions?new=1', link: '새 세션' },
  { icon: Upload, title: '덱(K파일) 올리기', text: '세션 화면 파일 칸의 「업로드」. *INCLUDE 가 하위 폴더에 있으면 「폴더」 로 올리십시오.', to: '/sessions', link: '세션 목록' },
  { icon: Play, title: '오퍼레이션 실행 · 결과 받기', text: '세션 화면 「오퍼레이션 실행」 에서 고르고 실행하십시오. 끝나면 알림이 뜨고 작업 화면에서 산출을 받습니다.', to: '/operations', link: '할 수 있는 일' },
  { icon: FileBarChart, title: '리포트 판독', text: '낙하 · 충격 리포트 HTML 을 세션 리포트 칸에 올리면 파트 위험도 · 방향 · 핫스팟 분석이 열립니다.', to: '/sessions', link: '세션 목록' },
]

export function GettingStarted({ compact = false }: { compact?: boolean }) {
  return (
    <Card>
      <CardHeader className="font-medium text-sm flex items-center gap-2">
        <Compass size={14} className="text-primary" aria-hidden /> 처음이라면
        {compact && <Link to="/guide" className="ml-auto text-xs text-primary hover:underline">길잡이 전체 →</Link>}
      </CardHeader>
      <CardBody>
        <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((s, i) => (
            <li key={s.title} className="flex gap-2.5">
              <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-primary/15 text-primary text-xs font-semibold" aria-hidden>{i + 1}</span>
              <div className="min-w-0 text-sm">
                <div className="font-medium flex items-center gap-1.5"><s.icon size={14} className="text-muted" aria-hidden /> {s.title}</div>
                <p className="text-xs text-muted mt-0.5">{s.text}</p>
                <Link to={s.to} className="text-xs text-primary hover:underline">{s.link} →</Link>
              </div>
            </li>
          ))}
        </ol>
      </CardBody>
    </Card>
  )
}
