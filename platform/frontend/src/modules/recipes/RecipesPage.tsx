// 레시피 찾기 /recipes — 검색어 · 종류 · 태그로 찾고(주소에 남는다 · 쪽 넘김 total), 새 레시피(또는 새 판)를 올린다(recipe_search · recipe_propose)
import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { FlaskConical, Plus, X } from 'lucide-react'
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, FormField, Input, Select, Spinner, Textarea } from '@/shared/ui/ui'
import { PageHeader } from '@/shared/components/PageHeader'
import { Pagination } from '@/shared/components/Pagination'
import { QueryError } from '@/shared/components/QueryError'
import { errorMessage } from '@/shared/api/client'
import { REPORT_KIND_LABEL, label } from '@/shared/lib/labels'
import { NAME_RE, RECIPE_LIMIT, csv, proposeRecipe, searchRecipes, type RecipeMeta } from './api'

const KINDS = ['sphere', 'impact', 'deep'] as const

// 올리기 폼의 시작 코드 — run(reports, params) 와 test_*() 하나(허용 import 는 stdlib 일부 · numpy · scipy · recipe_kit)
const STARTER = `def run(reports, params):
    out = []
    for rep in reports:
        out.append({"report": rep.id, "n_cases": len(rep.cases)})
    return {"reports": out}


def test_counts_cases():
    import recipe_kit
    rep = recipe_kit.make_report(kind="sphere", cases=[{"case_key": "a"}, {"case_key": "b"}])
    assert run([rep], {})["reports"][0]["n_cases"] == 2
`

export function RecipesPage() {
  const [sp, setSp] = useSearchParams()
  const get = (k: string) => sp.get(k) ?? ''
  const offset = Math.max(0, Number(sp.get('offset')) || 0)
  const set = (patch: Record<string, string | number | null>) => {
    const next = new URLSearchParams(sp)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === '' || (k === 'offset' && v === 0)) next.delete(k)
      else next.set(k, String(v))
    }
    if (!('offset' in patch)) next.delete('offset')
    setSp(next, { replace: true })
  }
  const [text, setText] = useState(get('q'))
  useEffect(() => { setText(get('q')) }, [sp]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (text === get('q')) return
    const t = setTimeout(() => set({ q: text.trim() }), 400)
    return () => clearTimeout(t)
  }, [text]) // eslint-disable-line react-hooks/exhaustive-deps
  const [proposing, setProposing] = useState(sp.get('new') === '1')

  const found = useQuery({
    queryKey: ['recipes', get('q'), get('kind'), get('tag'), offset],
    queryFn: () => searchRecipes({ q: get('q'), kind: get('kind'), tag: get('tag'), offset }),
    placeholderData: (prev) => prev,
  })
  const rows = found.data?.items ?? []
  const filtered = !!(get('q') || get('kind') || get('tag'))

  return (
    <div>
      <PageHeader title="레시피"
                  desc="빌드 없이 쌓이는 분석 함수입니다 — 새 분석 코드를 쓰기 전에 먼저 찾아보십시오. 고른 레시피는 내 세션의 리포트로 돌리고, 쓸모 있었으면 평가를 남기십시오. 등록된 판과 내가 올린 초안 · 후보가 보이고, 내린 레시피는 빠집니다."
                  actions={<Button variant="primary" onClick={() => setProposing((v) => !v)} aria-expanded={proposing}>
                    <Plus size={15} aria-hidden /> 새 레시피 올리기
                  </Button>} />

      {proposing && <ProposeForm onClose={() => setProposing(false)} />}

      <Card className="mb-4">
        <CardBody className="flex flex-wrap items-end gap-3">
          <FormField label="찾는 글(이름 · 제목 · 질문 · 태그)" className="w-72 max-w-full">
            <Input type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder="예 threshold · 접촉" />
          </FormField>
          <FormField label="리포트 종류" className="w-40">
            <Select value={get('kind')} onChange={(e) => set({ kind: e.target.value })}>
              <option value="">모두</option>
              {KINDS.map((k) => <option key={k} value={k}>{label(REPORT_KIND_LABEL, k)}</option>)}
            </Select>
          </FormField>
          <FormField label="태그(글자 그대로)" className="w-40">
            <Input value={get('tag')} onChange={(e) => set({ tag: e.target.value.trim() })} placeholder="예 angles" />
          </FormField>
          {filtered && (
            <Button variant="ghost" onClick={() => setSp(new URLSearchParams(), { replace: true })}><X size={14} aria-hidden /> 거르기 지우기</Button>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader className="flex items-center justify-between gap-2 flex-wrap">
          <span className="text-sm font-medium flex items-center gap-2"><FlaskConical size={15} className="text-primary" aria-hidden />
            레시피 {found.data ? `${found.data.total}개` : ''}</span>
          {found.data && <Pagination offset={offset} limit={RECIPE_LIMIT} count={rows.length} total={found.data.total} onChange={(o) => set({ offset: o })} />}
        </CardHeader>
        <CardBody className="p-0">
          {found.isLoading ? <div className="p-6 text-center"><Spinner /></div>
            : found.isError ? <QueryError className="m-3" error={found.error} onRetry={() => found.refetch()} what="레시피를 찾지 못했습니다" />
            : !rows.length ? <EmptyState title={filtered ? '걸리는 레시피가 없습니다' : '쌓인 레시피가 없습니다'}
                                         hint="즉석으로 짠 분석이 효과를 봤으면 「새 레시피 올리기」 로 올리십시오 — 다음부터 남도 씁니다." />
            : (
              <ul className="divide-y divide-border">
                {rows.map((r) => (
                  <li key={r.name} className="px-4 py-3 text-sm flex flex-wrap items-start gap-x-3 gap-y-1">
                    <div className="flex-1 min-w-[16rem]">
                      <Link to={`/recipes/${encodeURIComponent(r.name)}`} className="font-medium text-primary hover:underline mono">{r.name}</Link>
                      {r.meta.title && <span className="ml-2">{r.meta.title}</span>}
                      {r.meta.question && <div className="text-xs text-muted mt-0.5">{r.meta.question}</div>}
                      {r.meta.when_to_use && <div className="text-xs text-muted">쓸 때 — {r.meta.when_to_use}</div>}
                    </div>
                    <div className="flex flex-wrap items-center gap-1">
                      {r.registered ? <Badge tone="succeeded">등록 v{r.current_version}</Badge> : <Badge tone="running">등록 전</Badge>}
                      {r.has_draft && <Badge tone="default" title="볼 수 있는 등록 전 판(초안 · 후보)이 있습니다 — 내가 올린 판 · 내 레시피의 판(관리자는 모두)">초안 · 후보 있음</Badge>}
                      {(r.meta.kinds ?? []).map((k) => <Badge key={k}>{label(REPORT_KIND_LABEL, k)}</Badge>)}
                      {(r.meta.tags ?? []).map((t) => (
                        <button key={t} type="button" className="text-[11px] text-muted hover:text-primary" onClick={() => set({ tag: t })}
                                aria-label={`태그 ${t} 로 거르기`}>#{t}</button>
                      ))}
                      <span className="text-xs text-muted" title="이 판의 실행 가운데 「쓸모 있었습니다」 평가를 받은 수">쓸모 {r.useful_count}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
        </CardBody>
      </Card>
    </div>
  )
}

/** 새 레시피(또는 같은 이름의 다음 판) 올리기 — 정적 검사 → 자기 시험(+앞 판 호환) → 후보 · 초안. 판은 올린 뒤 상세에서 본다. */
function ProposeForm({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [title, setTitle] = useState('')
  const [question, setQuestion] = useState('')
  const [whenToUse, setWhenToUse] = useState('')
  const [kinds, setKinds] = useState<string[]>([...KINDS])
  const [needsData, setNeedsData] = useState(false)
  const [minR, setMinR] = useState('1')
  const [maxR, setMaxR] = useState('8')
  const [tags, setTags] = useState('')
  const [params, setParams] = useState('')
  const [code, setCode] = useState(STARTER)
  const [err, setErr] = useState<string | null>(null)

  const problems: string[] = []
  if (name && !NAME_RE.test(name)) problems.push('이름은 소문자로 시작하는 소문자 · 숫자 · 밑줄 3~64자입니다')
  if (!kinds.length) problems.push('리포트 종류를 하나 이상 고르십시오')
  const mn = Number(minR), mx = Number(maxR)
  if (!Number.isInteger(mn) || !Number.isInteger(mx) || mn < 0 || mx < mn) problems.push('리포트 수는 0 이상의 정수이고 최소 ≤ 최대입니다')
  let paramDoc: Record<string, string> = {}
  if (params.trim()) {
    try {
      const v: unknown = JSON.parse(params)
      if (v && typeof v === 'object' && !Array.isArray(v)) paramDoc = v as Record<string, string>
      else problems.push('인자 설명은 JSON 묶음({"인자": "설명"})입니다')
    } catch {
      problems.push('인자 설명이 JSON 으로 읽히지 않습니다')
    }
  }
  if (!/\bdef\s+run\s*\(/.test(code) || !/\bdef\s+test_\w*\s*\(/.test(code)) problems.push('코드에 run(reports, params) 와 test_*() 가 있어야 합니다')

  const propose = useMutation({
    mutationFn: () => {
      const meta: RecipeMeta = {
        title, question, when_to_use: whenToUse, kinds, needs: needsData ? ['data'] : [],
        inputs: { min_reports: mn, max_reports: mx }, params: paramDoc, tags: csv(tags),
      }
      return proposeRecipe({ name, code, meta })
    },
    onSuccess: (p) => navigate(`/recipes/${encodeURIComponent(p.name)}?proposed=${p.version}`),
    onError: (e) => setErr(errorMessage(e)),
  })
  const toggleKind = (k: string) => setKinds((ks) => (ks.includes(k) ? ks.filter((x) => x !== k) : [...ks, k]))

  return (
    <Card className="mb-4">
      <CardHeader className="flex items-center justify-between">
        <span className="text-sm font-medium">새 레시피 올리기</span>
        <Button size="sm" variant="ghost" onClick={onClose} aria-label="올리기 폼 닫기"><X size={14} aria-hidden /></Button>
      </CardHeader>
      <CardBody className="space-y-3 text-sm">
        <p className="text-xs text-muted">
          같은 이름이 있으면 그 레시피의 다음 판이 됩니다. 올리면 정적 검사 → 자기 시험(앞 등록 판이 있으면 그 시험도)을 거쳐 후보가 되고, 시험이
          깨지면 초안으로 남습니다. 허용 import 는 stdlib 일부 · numpy · scipy · recipe_kit 뿐이고 파일 열기 · os · 던더 속성은 막힙니다.
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <FormField label="이름 *" hint="소문자 · 숫자 · 밑줄 3~64자(예 angles_over_threshold)">
            <Input value={name} onChange={(e) => setName(e.target.value.trim())} className="mono" />
          </FormField>
          <FormField label="제목"><Input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} /></FormField>
          <FormField label="무엇에 답하나(질문)"><Input value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={1000} /></FormField>
          <FormField label="쓸 때"><Input value={whenToUse} onChange={(e) => setWhenToUse(e.target.value)} maxLength={1000} /></FormField>
          <FormField label="태그(쉼표로)"><Input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="angles, threshold" /></FormField>
          <div className="flex gap-3">
            <FormField label="리포트 수 최소" className="w-28"><Input type="number" min={0} value={minR} onChange={(e) => setMinR(e.target.value)} /></FormField>
            <FormField label="최대" className="w-28"><Input type="number" min={0} value={maxR} onChange={(e) => setMaxR(e.target.value)} /></FormField>
          </div>
        </div>
        <fieldset className="flex flex-wrap items-center gap-3 text-xs">
          <legend className="text-xs font-medium text-muted mb-1">받는 리포트 종류</legend>
          {KINDS.map((k) => (
            <label key={k} className="inline-flex items-center gap-1"><input type="checkbox" checked={kinds.includes(k)} onChange={() => toggleKind(k)} />{label(REPORT_KIND_LABEL, k)}</label>
          ))}
          <label className="inline-flex items-center gap-1 ml-3" title="리포트 원본 데이터(data.json)도 받습니다 — 핫스팟 · 접촉 프로파일 같은 원본 블록">
            <input type="checkbox" checked={needsData} onChange={(e) => setNeedsData(e.target.checked)} />원본 데이터도 받기(needs data)
          </label>
        </fieldset>
        <FormField label="인자 설명(JSON 묶음 · 선택)" hint='예 {"metric": "지표 이름", "threshold": "문턱(MPa)"}'>
          <Textarea rows={2} value={params} onChange={(e) => setParams(e.target.value)} />
        </FormField>
        <FormField label="코드 *" hint="run(reports, params) 가 결과(JSON 으로 담을 수 있는 값)를 돌려주고, test_*() 가 recipe_kit.make_report(...) 로 작은 리포트를 만들어 잽니다.">
          <Textarea rows={16} value={code} onChange={(e) => setCode(e.target.value)} spellCheck={false} className="text-xs" />
        </FormField>
        {problems.length > 0 && <ul className="text-xs text-warning list-disc pl-5">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
        {err && <div role="alert" className="text-xs text-danger whitespace-pre-wrap">{err}</div>}
        <div className="flex gap-2">
          <Button variant="primary" disabled={!name || problems.length > 0 || propose.isPending} onClick={() => { setErr(null); propose.mutate() }}>
            {propose.isPending ? <Spinner /> : <Plus size={14} aria-hidden />} 올리기(검사 · 자기 시험)
          </Button>
          <Button variant="ghost" onClick={onClose}>닫기</Button>
        </div>
      </CardBody>
    </Card>
  )
}
