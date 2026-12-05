// 자동 파이프라인 제출 열쇠(idem_key) 훅 — 같은 입력이면 같은 열쇠(두 번 눌러도 한 번), 입력(세션 · 프로파일 · 캠페인)을 바꾸면 새 열쇠
import { useState } from 'react'
import { newIdemKey } from './api'

/** 제출 열쇠 — inputsKey(보낼 subject · 프로파일 · 캠페인을 글로 굳힌 것)가 같으면 같은 열쇠, 바뀌면 새 열쇠를 짓는다(검토 12-04 — 세션을
 *  바꿔도 열쇠가 그대로라 다른 세션의 제출이 앞 실행을 돌려받았다). 둘째 값은 사람이 「새 열쇠」 를 누를 때. 앞 그리기의 입력을 상태에 두는
 *  꼴이라(그리는 중에 고친다) 바뀐 그 그리기부터 새 열쇠다 */
export function useIdemKey(inputsKey: string): [string, () => void] {
  const [st, setSt] = useState(() => ({ inputs: inputsKey, key: newIdemKey() }))
  let cur = st
  if (st.inputs !== inputsKey) {
    cur = { inputs: inputsKey, key: newIdemKey() }
    setSt(cur)
  }
  return [cur.key, () => setSt({ inputs: inputsKey, key: newIdemKey() })]
}
