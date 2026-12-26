// 실행 폼의 참거짓 칸 시험 — 기본값이 켬(true)인 참거짓은 세 값(기본 · 켬 · 끔), 기본이면 칸을 보내지 않는다(사용자 결정 12-04). 기본값이 켬이 아니면 체크 상자 그대로
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import catalogData from '@opeditor-catalog'
import { opModel, type FieldSpec } from './schema'
import { OneField, sayError } from './OpForm'
import { RichText } from '@/shared/components/RichText'

afterEach(cleanup)

const ops = catalogData.operations
function boolFields(pred: (f: FieldSpec) => boolean): Array<{ op: string; f: FieldSpec }> {
  return ops.flatMap((o) => opModel(o).fields.filter((f) => f.def.types.length === 1 && f.def.types[0] === 'boolean' && pred(f)).map((f) => ({ op: o.name, f })))
}

describe('참거짓 칸', () => {
  it('기본값이 켬이면 「기본(켬)」 · 켬 · 끔 — 기본은 보내지 않는다(undefined)', () => {
    const svg = boolFields((f) => f.def.default === true).find((x) => x.op === 'section' && x.f.param.name === 'svg')
    expect(svg, '카탈로그 section 의 svg(기본 true)').toBeTruthy()
    const onChange = vi.fn()
    render(<OneField f={svg!.f} op={{ name: 'section' }} value={undefined} files={[]} parts={[]} warnings={[]} onChange={onChange} />)
    const box = screen.getByRole('combobox') as HTMLSelectElement
    expect(box.value).toBe('')
    expect([...box.options].map((o) => o.textContent)).toEqual(['기본(켬)', '켬', '끔'])
    fireEvent.change(box, { target: { value: 'off' } })
    fireEvent.change(box, { target: { value: 'on' } })
    fireEvent.change(box, { target: { value: '' } })
    expect(onChange.mock.calls.map((c) => c[0])).toEqual([false, true, undefined])
  })

  it('보낸 값(다시 돌리기)은 그대로 보인다 — false 는 「끔」', () => {
    const { f } = boolFields((x) => x.def.default === true)[0]
    render(<OneField f={f} op={{ name: 'x' }} value={false} files={[]} parts={[]} warnings={[]} onChange={() => {}} />)
    expect((screen.getByRole('combobox') as HTMLSelectElement).value).toBe('off')
  })

  it('기본값이 켬이 아니면 체크 상자', () => {
    const other = boolFields((f) => f.def.default !== true)[0]
    expect(other, '기본값이 켬이 아닌 참거짓 칸이 카탈로그에 있다').toBeTruthy()
    render(<OneField f={other.f} op={{ name: other.op }} value={undefined} files={[]} parts={[]} warnings={[]} onChange={() => {}} />)
    expect(screen.getByRole('checkbox')).toBeTruthy()
    expect(screen.queryByRole('combobox')).toBeNull()
  })
})

describe('사람이 읽는 글', () => {
  it('빠진 필수 칸은 한국어로, 나머지는 서버가 말한 그대로', () => {
    expect(sayError("(root): 'config' is a required property")).toBe('config 칸이 비었습니다')
    expect(sayError("parts.0: 'pid' is a required property")).toBe('parts.0 안의 pid 칸이 비었습니다')
    expect(sayError("(root): 3 is not of type 'string'")).toBe("(root): 3 is not of type 'string'")
  })

  it('카탈로그 설명의 굵은 글씨와 코드만 그리고 HTML 은 글자 그대로 둔다', () => {
    const { container } = render(<RichText text={'**규칙**: `eps_x` 는 비율\n<b>x</b> 2 ** 3'} />)
    expect(container.querySelector('strong')?.textContent).toBe('규칙')
    expect(container.querySelector('code')?.textContent).toBe('eps_x')
    expect(container.querySelector('b')).toBeNull()
    expect(container.textContent).toBe('규칙: eps_x 는 비율\n<b>x</b> 2 ** 3')
  })
})
