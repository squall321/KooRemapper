// 키를 아는 YAML 편집기 — CodeMirror 6 에 카탈로그 키 표의 고르기(자동 완성) · 경고(lint)를 붙인다. 지연 로드 조각(OpForm 이 lazy 로 부른다)
import { useEffect, useRef } from 'react'
import { EditorState } from '@codemirror/state'
import { EditorView, drawSelection, keymap, lineNumbers, placeholder as cmPlaceholder } from '@codemirror/view'
import { defaultKeymap, history, historyKeymap } from '@codemirror/commands'
import { indentUnit } from '@codemirror/language'
import { yaml } from '@codemirror/lang-yaml'
import { acceptCompletion, autocompletion, completionKeymap, startCompletion, type CompletionContext } from '@codemirror/autocomplete'
import { forceLinting, lintGutter, linter } from '@codemirror/lint'
import type { DocSpec } from './schema'
import { completeAt, lintDoc, type Diag, type EditorCtx } from './yamlLint'

export interface KeyYamlEditorProps {
  /** 이름표(aria-labelledby) · 설명(aria-describedby) — 편집 칸은 contenteditable 이라 label htmlFor 로 잇지 못한다 */
  labelledBy: string
  describedBy?: string
  value: string
  onChange: (text: string) => void
  doc: Pick<DocSpec, 'root' | 'kind'>
  ctx: EditorCtx
  onDiagnostics?: (d: Diag[]) => void
  placeholder?: string
}

const theme = EditorView.theme({
  '&': { fontSize: '12px', border: '1px solid hsl(var(--border))', borderRadius: '6px', backgroundColor: 'hsl(var(--bg))', color: 'hsl(var(--fg))' },
  '&.cm-focused': { outline: 'none', borderColor: 'hsl(var(--primary))', boxShadow: '0 0 0 2px hsl(var(--primary) / 0.3)' },
  '.cm-scroller': { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', minHeight: '12rem', maxHeight: '32rem', overflow: 'auto' },
  '.cm-gutters': { backgroundColor: 'hsl(var(--surface))', color: 'hsl(var(--muted))', borderRight: '1px solid hsl(var(--border))' },
  '.cm-content': { caretColor: 'hsl(var(--fg))' },
  '.cm-tooltip': { backgroundColor: 'hsl(var(--surface))', color: 'hsl(var(--fg))', border: '1px solid hsl(var(--border))' },
  '.cm-tooltip-autocomplete ul li[aria-selected]': { backgroundColor: 'hsl(var(--primary))', color: 'hsl(var(--primary-fg))' },
  '.cm-completionDetail': { color: 'inherit', opacity: '0.75', marginLeft: '0.75em' },
  '.cm-completionInfo': { whiteSpace: 'pre-wrap', maxWidth: '28rem' },
  '.cm-placeholder': { color: 'hsl(var(--muted))' },
})

export default function KeyYamlEditor({ labelledBy, describedBy, value, onChange, doc, ctx, onDiagnostics, placeholder }: KeyYamlEditorProps) {
  const host = useRef<HTMLDivElement>(null)
  const view = useRef<EditorView | null>(null)
  // 확장의 닫힌 셈이 늘 지금 값을 읽게 — 편집기는 한 번만 짓는다
  const live = useRef({ doc, ctx, onChange, onDiagnostics })
  live.current = { doc, ctx, onChange, onDiagnostics }

  useEffect(() => {
    const source = (cx: CompletionContext) => {
      const r = completeAt(cx.state.doc.toString(), cx.pos, live.current.doc, live.current.ctx)
      if (!r || !r.candidates.length) return null
      // 저절로 여는 것은 키 자리에서 글자를 칠 때뿐 — 값 자리는 Ctrl+Space(또는 키를 고른 뒤 이어서)로만 연다. 값을 치고 Enter 를 누르면
      // 줄이 바뀌어야 한다(저절로 열린 값 목록이 Enter 를 먹지 않게)
      if (!cx.explicit && (r.from === cx.pos || r.candidates[0].kind === 'value')) return null
      return {
        from: r.from,
        validFor: /^[\w.-]*$/,
        options: r.candidates.map((c) => ({
          label: c.label, detail: c.detail, info: c.info || undefined, boost: c.boost,
          type: c.kind === 'key' ? 'property' : 'constant',
          apply: (v: EditorView, _c: unknown, from: number, to: number) => {
            v.dispatch({ changes: { from, to, insert: c.insert }, selection: { anchor: from + c.insert.length }, userEvent: 'input.complete' })
            if (c.reopen) setTimeout(() => startCompletion(v), 0)
          },
        })),
      }
    }
    const lint = linter((v) => {
      const ds = lintDoc(v.state.doc.toString(), live.current.doc, live.current.ctx)
      live.current.onDiagnostics?.(ds)
      return ds.map((d) => ({ from: d.from, to: d.to, severity: d.severity, message: d.message }))
    }, { delay: 250 })
    const v = new EditorView({
      parent: host.current!,
      state: EditorState.create({
        doc: value,
        extensions: [
          lineNumbers(), history(), drawSelection(), yaml(), indentUnit.of('  '), EditorState.tabSize.of(2),
          // Tab 은 고르기 목록이 열렸을 때만 고른다 — 그 밖에는 다음 칸으로 간다(키보드만으로 빠져나갈 수 있게)
          keymap.of([{ key: 'Tab', run: acceptCompletion }, ...completionKeymap, ...historyKeymap, ...defaultKeymap]),
          autocompletion({ override: [source], icons: false, activateOnTyping: true }),
          lint, lintGutter(), theme, EditorView.lineWrapping,
          EditorView.contentAttributes.of({ 'aria-labelledby': labelledBy, ...(describedBy ? { 'aria-describedby': describedBy } : {}), 'aria-multiline': 'true' }),
          EditorView.updateListener.of((u) => { if (u.docChanged) live.current.onChange(u.state.doc.toString()) }),
          ...(placeholder ? [cmPlaceholder(placeholder)] : []),
        ],
      }),
    })
    view.current = v
    return () => { v.destroy(); view.current = null }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // 밖에서 글을 바꾸면(예제 채우기 · 다시 돌리기) 편집기에 넣는다
  useEffect(() => {
    const v = view.current
    if (v && v.state.doc.toString() !== value) v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: value } })
  }, [value])
  // 키 표 · 세션 파일 · 파트가 바뀌면 다시 견준다
  useEffect(() => { if (view.current) forceLinting(view.current) }, [doc, ctx])

  return <div ref={host} data-testid="key-yaml-editor" />
}
