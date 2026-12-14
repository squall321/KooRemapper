// 그림 Blob 을 <img> 로 띄우는 부품 — 붙을 때마다 blob 주소를 새로 짓고 그림이 그려지거나(onLoad) 그리지 못하면(onError) 바로 거둔다(콘솔 검토 10차 D1 · 11차 D1 · 사용자 결정 12-13 Q-a)
import { useEffect, useState, type ImgHTMLAttributes } from 'react'

/** 그림 Blob(svg · png)을 `<img>` 로 띄운다 — 사용자 결정 12-13 Q-a 「그림 blob 을 onLoad 뒤 바로 거둔다 — 그림은 그대로 그려지고 새 탭은 열리지
 *  않는다(원본 리포트 1 초 거두기와 같은 꼴).」
 *
 *  blob 주소는 콘솔과 같은 원천이라 살아 있는 동안 「이미지를 새 탭에서 열기」 로 그 SVG 가 콘솔 원천의 문서로 열린다(SVG 는 스크립트를 실을 수 있고
 *  남의 덱 · 산출에서 온 글이 든다). 그래서 주소는 이 부품이 붙을 때 짓고 그림이 그려지면 바로 거둔다 — 브라우저는 그려 둔 그림을 다시 받지 않으므로
 *  (창 크기 · 확대) 그림은 그대로이고, 새 탭은 ERR_FILE_NOT_FOUND 다. 다시 붙으면(닫았다 열기 · 목록을 다시 그림) 같은 Blob 에서 주소를 새로
 *  짓는다 — 거둔 주소를 다시 쓰지 않는다. 그리지 못해도(onError) 바로 거둔다 — 그리지 못한 Blob(XHTML 뿌리 따위)의 주소가 살아 있으면 새 탭에서
 *  콘솔 원천의 문서로 열려 그 안 스크립트가 토큰을 읽는다(콘솔 검토 11차 D1 — 크로미움 · 파이어폭스 둘 다).
 *
 *  ⚠ `<img>` 로만 띄운다 — `<img>` 로 불러들인 SVG 는 스크립트가 돌지 않는다. `dangerouslySetInnerHTML` · `<object>` · `<iframe>` 으로 바꾸면 그
 *  보호가 사라진다. */
export function BlobImg({ blob, ...img }: { blob: Blob } & Omit<ImgHTMLAttributes<HTMLImageElement>, 'src' | 'onLoad' | 'onError'>) {
  const [src, setSrc] = useState<string | null>(null)
  useEffect(() => {
    const url = URL.createObjectURL(blob)
    setSrc(url)
    return () => URL.revokeObjectURL(url)
  }, [blob])
  return src ? <img {...img} src={src} onLoad={() => URL.revokeObjectURL(src)} onError={() => URL.revokeObjectURL(src)} /> : null
}
