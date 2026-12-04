// 알림의 「내 세션」 가리기 — 내 세션 목록(첫 쪽 · 상한 1000)에 없는 세션은, 목록이 잘렸으면 하나씩 물어 가린다(검토 12-04 — 내 세션이 1000 개를 넘으면 그 뒤 세션의 사건을 「내 것 아님」 으로 버렸다)
export interface MineList {
  items: Array<{ id: string; name: string }>
  /** 내 세션이 더 있다(목록이 상한에서 잘렸다) */
  truncated: boolean
}
/** 세션 하나 묻기 — 못 물으면 null */
export type SessionLookup = (id: string) => Promise<{ name: string; mine?: boolean } | null>
/** 물어본 세션 — 내 것이면 이름, 남의 것이면 false. 못 물은 것은 넣지 않는다(다음에 다시 묻는다) */
export type MineCache = Map<string, string | false>

/** 사건 세션들 가운데 내 세션의 이름표(id → 이름)와 못 가린 세션(물어보지 못함 — 알림이 버리지 않는다).
 *  목록에 있으면 내 것, 목록이 잘리지 않았는데 없으면 남의 것, 잘렸으면 cache · lookup 으로 묻는다 */
export async function resolveMine(ids: Iterable<string>, list: MineList, lookup: SessionLookup, cache: MineCache):
  Promise<{ names: Map<string, string>; unknown: Set<string> }> {
  const names = new Map(list.items.map((s) => [s.id, s.name]))
  const unknown = new Set<string>()
  if (!list.truncated) return { names, unknown }
  for (const id of new Set(ids)) {
    if (names.has(id)) continue
    let got = cache.get(id)
    if (got === undefined) {
      const s = await lookup(id)
      if (s === null) { unknown.add(id); continue }
      got = s.mine === false ? false : s.name
      cache.set(id, got)
    }
    if (got !== false) names.set(id, got)
  }
  return { names, unknown }
}
