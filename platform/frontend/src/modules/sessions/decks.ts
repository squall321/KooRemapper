// 세션의 파일 가운데 덱 고르기 — 요소가 있는 K파일, 다른 덱이 부르지 않는 덱, 처음 보일 덱
import type { SessionDetail, SessionFile } from '@/shared/api/types'

const baseName = (n: string) => n.split(/[\\/]/).pop()!.toLowerCase()

/** 인클루드만 부르는 주 덱은 그 파일들이 오기 전까지 요소가 0 이다 — 주 덱이면 요소가 없어도 덱으로 친다(서버가 빠진 파일을 말한다) */
export const isDeck = (f: SessionFile, main?: number) => f.id === main || (typeof f.meta?.elements === 'number' && f.meta.elements > 0)

/** 억지끼움에 쓰는 부품 정보 · 설치 정보가 될 수 있는 파일 — 올린 zip · JSON(세트 상세의 기록은 아니다) */
export const isPressfitFile = (f: SessionFile) => f.kind === 'input' && /\.(zip|json)$/i.test(f.filename) && !/\.setdeck\.json$/i.test(f.filename)

/** 다른 덱이 부르는 인클루드를 뺀 덱들 */
export function topDecks(files: SessionFile[], main?: number): SessionFile[] {
  const decks = files.filter((f) => isDeck(f, main))
  const called = new Set(decks.flatMap((f) => f.meta?.includes ?? []).map(baseName))
  return decks.filter((f) => !called.has(baseName(f.filename)))
}

/** 처음 보일 덱 — 서버가 정한 주 덱, 못 정했으면 요소가 가장 많은 올린 덱(서버의 목록 요지와 같은 규칙) */
export function firstDeck(session: SessionDetail): { file: SessionFile | undefined; guessed: boolean } {
  const files = session.files ?? []
  const main = files.find((f) => f.id === session.main_deck?.file_id)
  if (main) return { file: main, guessed: false }
  const tops = topDecks(files)
  const pool = tops.some((f) => f.kind === 'input') ? tops.filter((f) => f.kind === 'input') : tops
  const best = [...pool].sort((x, y) => (y.meta?.elements ?? 0) - (x.meta?.elements ?? 0) || x.id - y.id)[0]
  return { file: best, guessed: pool.length > 1 }
}
