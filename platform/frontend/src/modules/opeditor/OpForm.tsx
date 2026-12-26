// 오퍼레이션 실행 폼 — 카탈로그 키 표로 칸과 키를 아는 YAML 편집기를 그리고, 서버 검사(POST /operations/{op}/validate)를 거쳐 낸다(세션 화면의 한 벌)
import { Suspense, lazy, useEffect, useId, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Play } from 'lucide-react'
import { createJob, getOperation, listOperations } from '@/shared/api/endpoints'
import type { OperationDetail, SessionFile } from '@/shared/api/types'
import { Badge, Button, Input, Label, Select, Spinner } from '@/shared/ui/ui'
import { errorMessage } from '@/shared/api/client'
import { QueryError } from '@/shared/components/QueryError'
import { InvocationBadges } from '@/shared/components/Labels'
import { RichText } from '@/shared/components/RichText'
import { CAT_LABEL, groupOps, opLabel } from '@/shared/lib/operations'
import { OptionReference } from '@/modules/operations/OptionReference'
import { OpStart } from './OpStart'
import { argsFromEditor, editorValuesFromArgs, fieldWarnings, opModel, type DocSpec, type EditorValues, type FieldSpec } from './schema'
import type { Diag, EditorCtx, PartRef } from './yamlLint'
import { validateOperation } from './api'

// CodeMirror 는 실행 폼을 열 때만 받는다(첫 화면 묶음에 넣지 않는다)
const KeyYamlEditor = lazy(() => import('./KeyYamlEditor'))

/** 폼을 채우라는 요청 — 다시 돌리기(인자) · 카탈로그의 「이 세션에서 돌리기」(예제). nonce 가 바뀔 때마다 한 번 */
export interface OpRequest {
  op: string
  args?: Record<string, unknown> | null
  example?: boolean
  rerunFrom?: string | null
  nonce: number
}

const EMPTY: EditorValues = { fields: {}, docs: {} }

export function OpForm({ sessionId, files, deckId, request, onOpChange }: {
  sessionId: string
  files: SessionFile[]
  /** 고르기 전에 권할 일을 뽑을 덱 — 개요 탭이 처음 보이는 덱 */
  deckId?: number
  request?: OpRequest | null
  /** 고른 오퍼레이션이 바뀌면(주소의 ?op= 를 맞춘다) */
  onOpChange?: (op: string) => void
}) {
  const qc = useQueryClient()
  const ops = useQuery({ queryKey: ['operations'], queryFn: listOperations })
  const grouped = useMemo(() => groupOps(ops.data ?? []), [ops.data])
  const [opName, setOpName] = useState('')
  const opDetail = useQuery<OperationDetail>({ queryKey: ['operation', opName], queryFn: () => getOperation(opName), enabled: !!opName })
  const op = opDetail.data?.name === opName ? opDetail.data : undefined
  const model = useMemo(() => (op ? opModel(op) : null), [op])

  const [values, setValues] = useState<EditorValues>(EMPTY)
  const [pending, setPending] = useState<{ args?: Record<string, unknown> | null; example?: boolean } | null>(null)
  const [rerunFrom, setRerunFrom] = useState<string | null>(null)
  const [exampleShown, setExampleShown] = useState(false)
  const [diags, setDiags] = useState<Record<string, Diag[]>>({})
  const [err, setErr] = useState<string | null>(null)

  const reset = (name: string) => {
    setOpName(name); setValues(EMPTY); setDiags({}); setErr(null); setExampleShown(false)
  }
  useEffect(() => {
    if (!request) return
    reset(request.op)
    setRerunFrom(request.rerunFrom ?? null)
    setPending({ args: request.args, example: request.example })
  }, [request?.nonce]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!model || !op || !pending) return
    if (pending.args) setValues(editorValuesFromArgs(model, pending.args))
    else if (pending.example) { setValues(editorValuesFromArgs(model, op.example.args)); setExampleShown(true) }
    setPending(null)
  }, [model, op, pending])

  function selectOp(name: string) {
    reset(name)
    setRerunFrom(null)
    setPending(null)
    onOpChange?.(name)
  }
  function fillExample() {
    if (!model || !op) return
    setValues(editorValuesFromArgs(model, op.example.args))
    setDiags({})
    setExampleShown(true)
  }

  // 세션 파일 · 덱의 파트 — 파일 칸 · 파트 번호 칸의 고르기 목록(덱을 고른 칸이 있으면 그 덱의 파트, 없으면 모든 덱)
  const fileNames = useMemo(() => files.map((f) => f.filename), [files])
  const deckName = useMemo(() => {
    for (const f of model?.fields ?? []) {
      const v = values.fields[f.param.name]
      if (f.def.types.includes('file') && !f.def.output && typeof v === 'string' && fileNames.includes(v)) return v
    }
    for (const text of Object.values(values.docs)) {
      const m = /^(?:model|base_model)\s*:\s*['"]?([^'"#\n]+?)['"]?\s*$/m.exec(text)
      if (m && fileNames.includes(m[1])) return m[1]
    }
    return ''
  }, [model, values, fileNames])
  const parts: PartRef[] = useMemo(() => {
    const decks = files.filter((f) => f.meta?.modelmeta?.parts?.length)
    const chosen = decks.filter((f) => f.filename === deckName)
    return (chosen.length ? chosen : decks).flatMap((f) => (f.meta?.modelmeta?.parts ?? []).map((p) => ({ pid: p.pid, title: p.title, file: f.filename })))
  }, [files, deckName])
  const ctx: EditorCtx = useMemo(() => ({ files: fileNames, parts }), [fileNames, parts])

  const built = useMemo(() => (model ? argsFromEditor(model, values) : null), [model, values])
  const fWarn = useMemo(() => (model ? fieldWarnings(model, values.fields, ctx) : []), [model, values.fields, ctx])
  // 오류가 있는 문서 수(읽히지 않는 글은 진단과 인자 셈이 함께 말한다 — 한 번만 센다)
  const docErrors = (model?.docs ?? []).filter((d) => (diags[d.param.name] ?? []).some((g) => g.severity === 'error')
    || built?.errors.some((e) => e.param === d.param.name)).length

  // 서버 검사 — 잡 생성과 같은 검사를 쉬는 틈에 미리(막는 것은 여기서 나온 오류뿐)
  const argsKey = built && !built.errors.length ? JSON.stringify(built.args) : null
  const [checkedKey, setCheckedKey] = useState<string | null>(null)
  useEffect(() => { const t = setTimeout(() => setCheckedKey(argsKey), 400); return () => clearTimeout(t) }, [argsKey])
  const check = useQuery({
    queryKey: ['op-validate', opName, checkedKey],
    queryFn: ({ signal }) => validateOperation(opName, JSON.parse(checkedKey!) as Record<string, unknown>, signal),
    enabled: !!model && !!checkedKey, staleTime: 60_000, retry: false,
  })
  const fresh = checkedKey === argsKey && !!argsKey
  const serverErrors = fresh && check.data && !check.data.valid ? check.data.errors : []

  const run = useMutation({
    mutationFn: () => createJob(sessionId, opName, built!.args),
    onSuccess: () => { setErr(null); qc.invalidateQueries({ queryKey: ['jobs', sessionId] }) },
    onError: (e) => setErr(errorMessage(e)),
  })
  const blocked = !model || !built || docErrors > 0 || serverErrors.length > 0
  // 아직 아무 칸도 채우지 않았다 — 비어 있어 걸리는 것은 오류가 아니라 할 일이다
  const untouched = !Object.keys(values.fields).length && !Object.values(values.docs).some((t) => t.trim())
  const warnCount = fWarn.length + Object.values(diags).flat().filter((d) => d.severity === 'warning').length

  return (
    <div className="space-y-3">
      {rerunFrom != null && opName && (
        <div className="rounded border border-primary/40 bg-primary/10 px-2 py-1.5 text-xs">
          다시 돌리기 — {rerunFrom ? <Link to={`/jobs/${rerunFrom}`} className="underline">작업 {rerunFrom.slice(-6)}</Link> : '앞 작업'} 의 인자를 채웠습니다. 살펴보고 실행하십시오.
        </div>
      )}
      <Select value={opName} onChange={(e) => selectOp(e.target.value)} aria-label="오퍼레이션 고르기">
        <option value="">오퍼레이션 선택…</option>
        {grouped.map(([cat, list]) => (
          <optgroup key={cat} label={CAT_LABEL[cat] ?? cat}>
            {list.map((o) => <option key={o.name} value={o.name} title={o.summary}>{opLabel(o.name, o.summary)} · {o.name}</option>)}
          </optgroup>
        ))}
      </Select>
      {ops.isError && <QueryError error={ops.error} onRetry={() => ops.refetch()} what="오퍼레이션 목록을 불러오지 못했습니다" />}
      {!opName && ops.data && <OpStart sessionId={sessionId} deckId={deckId} ops={ops.data} onPick={selectOp} />}
      {opName && opDetail.isLoading && <Spinner />}
      {opDetail.isError && <QueryError error={opDetail.error} onRetry={() => opDetail.refetch()} what="오퍼레이션 설명을 불러오지 못했습니다" />}
      {op && model && (
        <>
          <div className="flex items-center gap-2 text-xs text-muted">
            <InvocationBadges invocation={op.invocation} configStyle={op.config_style} />
            {op.requires_gmsh && <Badge tone="canceled">gmsh 필요</Badge>}
            <span className="flex-1" />
            <Button size="sm" variant="ghost" onClick={fillExample}>예제 채우기</Button>
          </div>
          <p className="text-xs text-muted">{op.description}</p>
          {exampleShown && (
            <div className="rounded border border-border bg-bg px-2 py-1.5 text-xs" role="note" aria-label="예제 노트">
              <span className="font-medium">예제</span> — {op.example.note || '설명 없음'}
              {op.example_folder && <span className="text-muted"> · 리포의 {op.example_folder}</span>}
              <div className="text-muted mt-0.5">예제의 파일 이름은 세션 파일로 바꿔야 합니다 — 파일 칸 · 편집기의 값 자리에서 세션 파일을 고르십시오.</div>
            </div>
          )}

          <Fields fields={model.fields} op={op} values={values.fields} files={files} parts={parts} warnings={fWarn}
                  onChange={(name, v) => setValues((cur) => {
                    const next = { ...cur.fields }
                    if (v === undefined || v === '') delete next[name]
                    else next[name] = v
                    return { ...cur, fields: next }
                  })} />

          {model.docs.map((d) => (
            <DocField key={`${opName}:${d.param.name}`} doc={d} text={values.docs[d.param.name] ?? ''} ctx={ctx} diags={diags[d.param.name] ?? []}
                      parseError={built?.errors.find((e) => e.param === d.param.name)?.message}
                      onChange={(t) => setValues((cur) => ({ ...cur, docs: { ...cur.docs, [d.param.name]: t } }))}
                      onDiagnostics={(ds) => setDiags((cur) => ({ ...cur, [d.param.name]: ds }))} />
          ))}


          <div role="status" aria-live="polite" aria-label="서버 검사" className="text-xs space-y-1">
            {docErrors > 0 ? <div className="text-danger">편집기 오류 — YAML 문서 {docErrors}개를 고쳐야 낼 수 있습니다</div>
              : !argsKey ? null
              : !fresh || check.isFetching ? <div className="text-muted flex items-center gap-1"><Spinner className="h-3 w-3" /> 서버 검사 중…</div>
              : check.isError ? <div className="text-muted">서버 검사를 못 했습니다 — 낼 때 다시 봅니다({errorMessage(check.error)})</div>
              : serverErrors.length && untouched ? <div className="text-muted">* 표시한 칸을 채우면 서버가 미리 검사합니다. 예제 채우기로 시작해도 됩니다.</div>
              : serverErrors.length ? (
                <div className="text-danger">
                  서버 검사 — 오류 {serverErrors.length}건(이대로는 서버가 거절합니다)
                  <ul className="list-disc pl-4">{serverErrors.map((e) => <li key={e}>{sayError(e)}</li>)}</ul>
                </div>
              ) : <div className="text-success">서버 검사 — 통과{warnCount ? ` · 편집기 경고 ${warnCount}건(내는 것은 막지 않습니다)` : ''}</div>}
          </div>
          {err && <div className="text-xs text-danger whitespace-pre-wrap">{err}</div>}
          <Button variant="primary" className="w-full" onClick={() => run.mutate()} disabled={run.isPending || blocked}>
            <Play size={15} aria-hidden /> {run.isPending ? '제출 중…' : '실행'}
          </Button>
          {(op.keys?.length || op.presets?.length) ? <OptionReference keys={op.keys} presets={op.presets} collapsible /> : null}
          {op.notes && (
            <details className="text-xs">
              <summary className="cursor-pointer text-primary">알아 둘 것 — 제약과 기본값</summary>
              <RichText text={op.notes} className="mt-1.5 leading-relaxed text-muted" />
            </details>
          )}
        </>
      )}
    </div>
  )
}

/** 서버 검사의 글 — 빠진 필수 칸만 한국어로 옮기고 나머지는 서버가 말한 그대로 */
export function sayError(e: string): string {
  const m = /^(.+?): '([^']+)' is a required property$/.exec(e)
  return m ? `${m[1] === '(root)' ? '' : `${m[1]} 안의 `}${m[2]} 칸이 비었습니다` : e
}

function fieldLabel(f: FieldSpec) {
  return (
    <>
      {f.param.name}{f.param.required && <span className="text-danger">*</span>}
      <span className="text-muted/70 font-normal"> — {f.param.description}</span>
    </>
  )
}

/** 스칼라 인자 칸 — 꼴(카탈로그 params)마다: 참거짓 · 고르기(enum · choices) · 세션 파일 · 파트 번호(덱의 파트) · 수 · 글(출력 이름은 기본값 안내) */
function Fields({ fields, op, values, files, parts, warnings, onChange }: {
  fields: FieldSpec[]; op: OperationDetail; values: Record<string, unknown>; files: SessionFile[]; parts: PartRef[]
  warnings: { param: string; message: string }[]; onChange: (name: string, v: unknown) => void
}) {
  const groups: string[] = []
  for (const f of fields) if (f.param.group && !groups.includes(f.param.group)) groups.push(f.param.group)
  const one = (f: FieldSpec) => (
    <OneField key={f.param.name} f={f} op={op} value={values[f.param.name]} files={files} parts={parts}
              warnings={warnings.filter((w) => w.param === f.param.name).map((w) => w.message)} onChange={(v) => onChange(f.param.name, v)} />
  )
  if (!groups.length) return <div className="space-y-3">{fields.map(one)}</div>
  return (
    <div className="space-y-2">
      {fields.filter((f) => !f.param.group).map(one)}
      {groups.map((g, i) => {
        const mine = fields.filter((f) => f.param.group === g)
        return (
          <details key={g} open={i === 0 || mine.some((f) => f.param.required)} className="rounded border border-muted/25 px-3 py-2">
            <summary className="cursor-pointer text-sm font-medium">{g} <span className="text-xs text-muted font-normal">({mine.length})</span></summary>
            <div className="space-y-3 pt-2">{mine.map(one)}</div>
          </details>
        )
      })}
    </div>
  )
}

/** 칸 하나(시험이 들인다) */
export function OneField({ f, op, value, files, parts, warnings, onChange }: {
  f: FieldSpec; op: Pick<OperationDetail, 'name'>; value: unknown; files: SessionFile[]; parts: PartRef[]; warnings: string[]; onChange: (v: unknown) => void
}) {
  const fid = `opf-${op.name}-${f.param.name}`
  const d = f.def
  const listId = `${fid}-list`
  const warn = warnings.length ? <div className="text-[11px] text-warning mt-0.5" id={`${fid}-warn`}>{warnings.join(' · ')}</div> : null
  const described = warnings.length ? `${fid}-warn` : undefined
  if (d.types.includes('boolean') && d.types.length === 1 && d.default === true) {
    // 기본값이 켬인 참거짓은 세 값 — 기본(칸을 보내지 않는다) · 켬 · 끔. 칸 하나(체크 상자)로는 「기본(켬)」 이 꺼진 칸으로 보였다(사용자 결정 12-04)
    return (
      <div>
        <Label htmlFor={fid} className="flex items-center gap-1 flex-wrap">{fieldLabel(f)}</Label>
        <Select id={fid} value={value === true ? 'on' : value === false ? 'off' : ''} aria-describedby={described}
                onChange={(e) => onChange(e.target.value === 'on' ? true : e.target.value === 'off' ? false : undefined)}>
          <option value="">기본(켬)</option>
          <option value="on">켬</option>
          <option value="off">끔</option>
        </Select>
        {warn}
      </div>
    )
  }
  if (d.types.includes('boolean') && d.types.length === 1) {
    return (
      <div>
        <label className="flex items-center gap-2 text-sm">
          <input id={fid} type="checkbox" checked={value === true} aria-describedby={[`${fid}-desc`, described].filter(Boolean).join(' ')}
                 onChange={(e) => onChange(e.target.checked)} />
          <span>{f.param.name}</span>
        </label>
        <div id={`${fid}-desc`} className="text-xs text-muted pl-6">— {f.param.description}{d.default !== undefined ? ` (기본값 ${String(d.default)})` : ''}</div>
        {warn}
      </div>
    )
  }
  const s = value === undefined || value === null ? '' : String(value)
  let input
  const ownValues = f.param.enum?.length ? f.param.enum : f.param.choices?.length ? f.param.choices : null
  if (ownValues) {
    input = (
      <Select id={fid} value={s} aria-describedby={described} onChange={(e) => onChange(e.target.value === '' ? undefined : castTo(d.types, e.target.value))}>
        <option value="">(선택{d.default !== undefined ? ` — 기본값 ${String(d.default)}` : ''})</option>
        {s && !ownValues.map(String).includes(s) && <option value={s}>{s} (허용값 밖)</option>}
        {ownValues.map((o) => <option key={String(o)} value={String(o)}>{String(o)}</option>)}
      </Select>
    )
  } else if (d.types.includes('file') && !d.output) {
    const names = files.map((x) => x.filename)
    input = (
      <Select id={fid} value={s} aria-describedby={described} onChange={(e) => onChange(e.target.value || undefined)}>
        <option value="">(파일 선택)</option>
        {s && !names.includes(s) && <option value={s}>{s} (세션에 없음)</option>}
        {names.map((n) => <option key={n} value={n}>{n}</option>)}
      </Select>
    )
  } else {
    const numeric = d.types.length > 0 && d.types.every((t) => t === 'number' || t === 'integer')
    const suggestions = d.pid ? parts.map((p) => ({ v: String(p.pid), l: `${p.pid} — ${p.title || '(제목 없음)'}` }))
      : d.values?.length ? d.values.map((v) => ({ v, l: v })) : []
    input = (
      <>
        <Input id={fid} type={numeric ? 'number' : 'text'} value={s} list={suggestions.length ? listId : undefined} aria-describedby={described}
               placeholder={d.default !== undefined && d.default !== null ? `${d.output ? '비우면 ' : '기본값: '}${String(d.default)}` : d.output ? '출력 이름' : ''}
               onChange={(e) => {
                 const raw = e.target.value
                 if (raw === '') return onChange(undefined)
                 if (numeric) {
                   const n = d.types.includes('integer') && !d.types.includes('number') ? parseInt(raw, 10) : parseFloat(raw)
                   if (!Number.isNaN(n)) onChange(n)
                 } else onChange(castTo(d.types, raw))
               }} />
        {suggestions.length > 0 && <datalist id={listId}>{suggestions.map((o) => <option key={o.v} value={o.v} label={o.l} />)}</datalist>}
      </>
    )
  }
  return (
    <div>
      <Label htmlFor={fid} className="flex items-center gap-1 flex-wrap">{fieldLabel(f)}</Label>
      {input}
      {warn}
    </div>
  )
}

/** 고른 글을 칸의 꼴로 — 정수 · 수 칸은 수로(서버 스키마가 꼴을 잰다). 글 칸은 그대로 */
function castTo(types: string[], raw: string): unknown {
  if (types.includes('string') || types.includes('enum') || types.includes('file') || !types.length) return raw
  const n = Number(raw)
  return Number.isFinite(n) && (types.includes('number') || (types.includes('integer') && Number.isInteger(n))) ? n : raw
}

/** 설정 · 목록 · 묶음 인자 하나 — 키를 아는 YAML 편집기와 그 경고 목록 */
function DocField({ doc, text, ctx, diags, parseError, onChange, onDiagnostics }: {
  doc: DocSpec; text: string; ctx: EditorCtx; diags: Diag[]; parseError?: string
  onChange: (t: string) => void; onDiagnostics: (d: Diag[]) => void
}) {
  const base = useId()
  const lid = `${base}-label`
  const hid = `${base}-hint`
  const p = doc.param
  const nKeys = countKeys(doc.root)
  const shownErr = parseError && !diags.some((d) => d.severity === 'error') ? parseError : null
  return (
    <div className="space-y-1">
      <div id={lid} className="text-xs font-medium text-muted">
        {p.name}{p.required && <span className="text-danger">*</span>}
        <span className="text-muted/70 font-normal"> — {p.description || (doc.kind === 'config' ? '설정 YAML' : doc.kind === 'array' ? '목록(YAML)' : '묶음(YAML)')}</span>
      </div>
      <div id={hid} className="text-[11px] text-muted">
        {nKeys ? `키 표 ${nKeys}개 — Ctrl+Space(또는 글자를 치면) 고르기 · ↑↓ 로 옮기고 Enter · Tab 으로 고르십시오. 모르는 키 · 꼴 의심은 경고입니다.`
          : '키 표가 없는 자리 — YAML 로 읽히는지만 봅니다.'}
      </div>
      <Suspense fallback={<div className="text-xs text-muted flex items-center gap-1"><Spinner className="h-3 w-3" /> 편집기를 불러옵니다…</div>}>
        <KeyYamlEditor labelledBy={lid} describedBy={hid} value={text} onChange={onChange} doc={doc} ctx={ctx} onDiagnostics={onDiagnostics}
                       placeholder={doc.kind === 'config' ? '키: 값 — 예제 채우기로 시작하거나 Ctrl+Space' : doc.kind === 'array' ? '- 항목' : '키: 값'} />
      </Suspense>
      {(diags.length > 0 || shownErr) && (
        <ul aria-label={`${p.name} 편집기 진단`} className="text-[11px] space-y-0.5">
          {shownErr && <li className="text-danger">오류 — {shownErr}</li>}
          {diags.map((d, i) => (
            <li key={i} className={d.severity === 'error' ? 'text-danger' : 'text-warning'}>
              {d.severity === 'error' ? '오류' : '경고'} {d.line}번째 줄 — {d.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function countKeys(n: DocSpec['root']): number {
  let c = 0
  const walk = (x: DocSpec['root']) => { for (const ch of x.children.values()) { c++; walk(ch) } if (x.item) walk(x.item) }
  walk(n)
  return c
}
