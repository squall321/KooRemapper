// 브라우저 안의 Blob 을 파일로 받는 단추의 몸 — 누를 때만 blob 주소를 짓고 받기를 시작한 뒤 바로 거둔다 · 받을 SVG 파일 이름 짓기(사용자 결정 12-13 Q2 · Q3)

/** Blob 을 name 으로 받는다 — 누를 때만 blob 주소를 짓고, 문서에 붙이지 않은 링크로 받기를 시작한 뒤 바로 거둔다. 사용자 결정 12-13 Q3 「누를
 *  때만 주소를 짓고 받은 뒤 바로 거두는 단추로 바꾼다(리포트 그림 내려받기와 같은 꼴) — 새 탭 길이 없어 UUID 이름이 생기지 않고 살아 있는 주소도
 *  남지 않는다. 「단면 비교와 같은」 을 지키려고 단면 비교의 내려받기도 같이 바꾼다.」
 *
 *  화면에 남는 링크가 없으니 「링크를 새 탭에서 열기」 길(받는 이름이 blob 주소의 UUID 였다)도 없다. 남의 덱 · 산출에서 온 SVG 는 octet-stream
 *  Blob 으로 넘긴다(보안 검토 R8). 리포트 그림(ReportVisuals)의 PNG · SVG 내보내기도 이 함수를 쓴다. */
export function downloadBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}

/** 받을 SVG 파일 이름 — 조각(무엇의 · 어떤 그림인지 · 지표 · 위치 따위)을 _ 로 잇고 .svg 를 붙인다. 파일 이름에 못 쓰는 글자 · 빈칸은 _ 로
 *  바꾸고 빈 조각은 뺀다 — 사람이 알아볼 이름(사용자 결정 12-13 Q2 · Q3 — 빈 조각이 이름에 `_` 로 남지 않게) */
export function svgFileName(parts: Array<string | null | undefined>): string {
  const safe = parts.map((p) => (p ?? '').replace(/[\\/:*?"<>|\s]+/g, '_').replace(/^[._]+|[._]+$/g, '')).filter(Boolean)
  return `${safe.join('_')}.svg`
}
