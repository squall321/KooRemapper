// 작은 tailwind-merge(twMerge.ts)의 성질 시험 — 프런트에 시험 러너가 없어 tsc 로 옮겨 node 로 돌린다
//
// 돌리기: platform/frontend 에서
//   T=$(mktemp -d) && node_modules/.bin/tsc --outDir "$T" --module commonjs --target es2020 --strict \
//     --skipLibCheck src/shared/lib/twMerge.ts src/shared/lib/twMerge.check.ts && node "$T/twMerge.check.js"
import { twMerge } from './twMerge'

let failed = 0
function check(name: string, got: string, want: string): void {
  const ok = got === want
  console.log(`${ok ? 'OK  ' : 'FAIL'} ${name}${ok ? '' : ` — got 「${got}」 want 「${want}」`}`)
  if (!ok) failed++
}

check('넘긴 폭이 w-full 을 덮는다', twMerge('h-9 w-full rounded-md border px-3 text-sm w-24'), 'h-9 rounded-md border px-3 text-sm w-24')
check('높이 · 글자 크기도 뒤가 이긴다', twMerge('h-9 text-sm h-8 text-xs'), 'h-8 text-xs')
check('글자 크기와 글자 색은 다른 묶음', twMerge('text-sm text-muted text-xs'), 'text-muted text-xs')
check('임의 크기는 크기 묶음', twMerge('text-sm text-[11px]'), 'text-[11px]')
check('변형 머리는 따로 센다', twMerge('w-full lg:w-44 w-28'), 'lg:w-44 w-28')
check('hover 색과 색은 다르다', twMerge('text-fg hover:text-danger'), 'text-fg hover:text-danger')
check('뒤의 p 는 앞의 px 를 지운다', twMerge('px-3 py-2 p-0'), 'p-0')
check('뒤의 px 는 앞의 p 를 남긴다(세로는 p 가 준다)', twMerge('p-4 px-2'), 'p-4 px-2')
check('min-w 와 w 는 다른 묶음', twMerge('w-full min-w-0 w-56'), 'min-w-0 w-56')
check('배경 색만 · 그라데이션은 그대로', twMerge('bg-bg bg-gradient-to-r bg-surface'), 'bg-gradient-to-r bg-surface')
check('모르는 클래스는 둘 다 둔다', twMerge('rounded-md rounded-lg flex-1 flex-none'), 'rounded-md rounded-lg flex-1 flex-none')
check('display', twMerge('inline-flex hidden'), 'hidden')
check('대괄호 안 쌍점은 머리가 아니다', twMerge('grid-cols-[a:b] w-1 w-2'), 'grid-cols-[a:b] w-2')
check('정렬은 따로', twMerge('text-left text-sm text-right'), 'text-sm text-right')
check('빈 칸 정리', twMerge('  a   b  '), 'a b')
check('굵기도 뒤가 이긴다', twMerge('text-base font-semibold text-sm font-medium'), 'text-sm font-medium')
check('줄 높이 붙은 크기는 크기다(색을 지우지 않는다)', twMerge('text-danger text-sm text-sm/6'), 'text-danger text-sm/6')
check('점으로 시작하는 임의 크기', twMerge('text-sm text-[.8rem] text-muted'), 'text-[.8rem] text-muted')
check('!important 는 따로 센다', twMerge('w-full !w-24 w-28'), '!w-24 w-28')
check('space-x-reverse 는 간격과 다르다', twMerge('space-x-2 space-x-reverse'), 'space-x-2 space-x-reverse')

if (failed) { console.log(`${failed} FAILED`); throw new Error('twMerge check failed') }
console.log('all ok')
