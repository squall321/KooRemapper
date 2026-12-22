// 덱 · 내보내기 보고를 표로 읽는 주소(OData) — 복사 단추와 Excel 에 붙이는 법 두 줄
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ClipboardCopy } from 'lucide-react'
import { api } from '@/shared/api/client'
import { Button, Input } from '@/shared/ui/ui'

/** 표가 있는 파일인가 — 서버(odata/edm.feed_of)와 같은 이름 규칙. .json 은 내보내기 보고만 단추를 보인다. */
export const hasTables = (filename: string) => /(\.(k|key|dyn|dynain|inc)|_export\.json)$/i.test(filename)

/** Excel 의 이름 · 비밀번호 로그인은 이 서버의 https 주소에서만 받는다(허브 주소로는 서버가 https 를 알 수 없다). */
export function loginBlock(address: string, basePath: string): string | null {
  if (basePath !== '/') return '허브로 연 주소에서는 Excel 의 이름 · 비밀번호 로그인을 받지 않습니다 — 이 서버의 https 주소로 연 콘솔에서 복사하십시오.'
  if (!address.startsWith('https://')) return 'http 주소에서는 Excel 의 이름 · 비밀번호 로그인을 받지 않습니다 — 콘솔을 https 로 열고 복사하십시오.'
  return null
}

export function TableAddress({ sessionId, fileId }: { sessionId: string; fileId: number }) {
  const [copied, setCopied] = useState(false)
  const address = new URL(`${api.defaults.baseURL}/sessions/${sessionId}/files/${fileId}/odata/`, window.location.origin).href
  const blocked = loginBlock(address, import.meta.env.BASE_URL)
  // 복사가 막히면(http · 권한) 칸을 눌러 고른 뒤 손으로 복사한다
  const copy = () => navigator.clipboard?.writeText(address).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500) }).catch(() => {})
  return (
    <div className="pt-2 mt-1 border-t border-border space-y-1">
      <div className="font-medium text-fg">표 주소(OData)</div>
      <div className="flex items-center gap-1.5">
        <Input readOnly value={address} aria-label="표 주소" onFocus={(e) => e.currentTarget.select()} className="mono h-8 text-xs" />
        <Button size="sm" className="shrink-0" onClick={copy}><ClipboardCopy size={13} aria-hidden /> {copied ? '복사됨' : '복사'}</Button>
      </div>
      {blocked && <div className="text-warning">{blocked}</div>}
      <div>Excel 에서 데이터 → 데이터 가져오기 → 기타 원본에서 → OData 피드를 고르고 이 주소를 붙입니다.</div>
      <div>
        자격 창에서 「기본」 을 고르고 사용자 이름은 아무 글, 비밀번호는 <Link to="/tokens" className="text-primary hover:underline">kr_ 토큰</Link>을 적습니다
        — 읽기만이 아니라 쓰기까지 되는 토큰이니 남에게 주지 마십시오.
      </div>
    </div>
  )
}
