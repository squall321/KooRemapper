// Typed API functions per resource.
import { api, readBlobError, unwrap } from './client'
import type {
  Attention,
  AngleGroupStats, Job, ModelMeta, OperationDetail, OperationSummary, PartEnergySeries, Report,
  ReportCase, ReportComparison, ReportDirectional, ReportEnergy, ReportFactQuery, ReportGeometry, ReportHeadline, ReportListItem,
  Page, ReportKind, ReportPartRisk, ReportPartSeries, ReportScatter, ScatterMetric, SessionDetail,
  SessionFile, SessionSummary, SessionVisibility, TokenCreated, TokenInfo, User, DeckCompareResult, DeriveResult, SessionLineage, SetDeckBuilt, SetDeckChoices, SetDeckLook,
  DeckOverview, DeckRef, PartSearch, SectionCompareResult, SurfaceMesh,
  ContactMetric, ReportAnalytics, ReportBehaviorClusters, ReportBlocks, ReportContactProfile, ReportHotspots, ReportMedia,
  PressfitCheckResult, PressmapConfigResult,
} from './types'

// auth
export async function login(email: string, password: string): Promise<string> {
  const { data } = await api.post('/auth/login', { email, password })
  return unwrap<{ access_token: string }>(data).access_token
}
export async function getMe(): Promise<User> {
  const { data } = await api.get('/me')
  return unwrap<User>(data)
}
export async function signup(email: string, password: string, display_name?: string): Promise<string> {
  const { data } = await api.post('/auth/signup', { email, password, display_name })
  return unwrap<{ access_token: string }>(data).access_token
}
export async function getAuthConfig(): Promise<{ allow_signup: boolean }> {
  const { data } = await api.get('/auth/config')
  return unwrap<{ allow_signup: boolean }>(data)
}
/** HEAX 포탈 게이트웨이 SSO — 프록시 헤더 기반 자동 로그인 (미구성/미로그인 시 throw). */
export async function ssoLogin(): Promise<string> {
  const { data } = await api.post('/auth/sso')
  return unwrap<{ access_token: string }>(data).access_token
}

// tokens
export async function listTokens(): Promise<TokenInfo[]> {
  const { data } = await api.get('/me/tokens')
  return unwrap<TokenInfo[]>(data)
}
export async function createToken(name: string, expires_days?: number | null): Promise<TokenCreated> {
  const { data } = await api.post('/me/tokens', { name, expires_days: expires_days ?? null })
  return unwrap<TokenCreated>(data)
}
export async function revokeToken(id: number): Promise<void> {
  await api.delete(`/me/tokens/${id}`)
}

// sessions
// 한 쪽(서버 기본 200개) — items 와 함께 total(전체 수) · truncated(뒤에 더 있다)를 그대로 넘긴다. 화면이 잘렸다고 말한다(B2)
// q — 이름 · 설명 · 과제에 든 글 · scope — all · mine · shared(서버가 자르기 전에 거른다 — total 은 거른 뒤의 수)
// brief — 행마다 덱의 요지와 작업 · 리포트 수를 함께(앞의 60줄까지)
export type SessionQuery = { q?: string; scope?: 'all' | 'mine' | 'shared'; limit?: number; offset?: number; brief?: boolean }
export async function listSessions(p: SessionQuery = {}): Promise<Page<SessionSummary>> {
  const { data } = await api.get('/sessions', { params: { ...p, q: p.q?.trim() || undefined } })
  return unwrap<Page<SessionSummary>>(data)
}
// 내 세션에서 지금 볼 것 — 실패로 남은 작업 · 오류 있는 덱 · 돌아온 덱 · 위험 소견, 그리고 도는 작업
export async function getAttention(): Promise<Attention> {
  const { data } = await api.get('/attention')
  return unwrap<Attention>(data)
}
// 공개 범위를 비우면 서버가 같은 그룹으로 시작한다(사용자 결정 12-01)
export async function createSession(name: string, description?: string, visibility?: SessionVisibility,
  derived_from?: { session_id: string; app: string; revision?: string; actor: 'person' }): Promise<SessionSummary> {
  const { data } = await api.post('/sessions', { name, description: description || undefined, visibility, derived_from })
  return unwrap<SessionSummary>(data)
}
export async function getSession(id: string): Promise<SessionDetail> {
  const { data } = await api.get(`/sessions/${id}`)
  return unwrap<SessionDetail>(data)
}
// 덱의 요지 · 작은 그림(그릴 수 없으면 4xx — 화면은 상자 그림으로 대신한다)
export async function deckOverview(sessionId: string, fileId: number): Promise<DeckOverview> {
  const { data } = await api.get(`/sessions/${sessionId}/files/${fileId}/overview`)
  return unwrap<DeckOverview>(data)
}
export async function deckThumbnail(sessionId: string, fileId: number, signal?: AbortSignal): Promise<Blob> {
  const { data } = await api.get(`/sessions/${sessionId}/files/${fileId}/thumbnail.png`, { responseType: 'blob', signal })
  return data as Blob
}
export async function updateSession(id: string, patch: Partial<{ name: string; description: string; status: string; task_key: string | null; dev_rev: string | null; visibility: SessionVisibility }>): Promise<SessionSummary> {
  const { data } = await api.patch(`/sessions/${id}`, patch)
  return unwrap<SessionSummary>(data)
}
// 보이는 남의 세션의 파일을 내 세션으로 복사한다(같은 그룹 공유 — 하나라도 못 가져오면 아무것도 안 가져온다)
export async function importSessionFiles(sessionId: string, fromSessionId: string, fileIds: number[]): Promise<SessionFile[]> {
  const { data } = await api.post(`/sessions/${sessionId}/files/import`, { from_session_id: fromSessionId, file_ids: fileIds })
  return unwrap<SessionFile[]>(data)
}
/** 덱 파일의 *PART 제목 한 줄을 제자리에서 바꾼다(MCP rename_session_part 와 같은 REST · 세션 주인만) — 파트가 인클루드 안이면 그 파일의 id */
export interface PartRenamed {
  session_id: string; file_id: number; part_id: number; title: string; old_title: string; line_no: number; sha256: string
  /** 그 파일 메타의 파트 줄(part_titles) — updated · ambiguous(같은 제목이 여럿이라 그대로) · absent */
  part_titles?: 'updated' | 'ambiguous' | 'absent'
  /** 그 파일을 *INCLUDE 하는 덱 가운데 메타를 다시 잰 덱 이름들 */
  reinspected?: string[]
}
export async function renameSessionPart(sessionId: string, partId: number, fileId: number, title: string): Promise<PartRenamed> {
  return unwrap<PartRenamed>((await api.patch(`/sessions/${sessionId}/parts/${partId}`, { file_id: fileId, title })).data)
}
export async function deleteSession(id: string): Promise<void> {
  await api.delete(`/sessions/${id}`)
}

// files
/** 올리기 진행 — 보낸 바이트 · 전체(모르면 null). 큰 덱 · 리포트를 올리는 동안 화면이 멈춘 것처럼 보이지 않게. */
export type UploadProgress = { loaded: number; total: number | null }
export type UploadOpts = { onProgress?: (p: UploadProgress) => void; signal?: AbortSignal }
function progressOpts(o?: UploadOpts) {
  return {
    signal: o?.signal,
    onUploadProgress: o?.onProgress
      ? (e: { loaded: number; total?: number }) => o.onProgress!({ loaded: e.loaded, total: e.total ?? null })
      : undefined,
  }
}
export async function uploadFiles(sessionId: string, files: File[], opts?: UploadOpts): Promise<SessionFile[]> {
  const fd = new FormData()
  // 폴더로 고른 파일은 `webkitRelativePath` 에 하위 경로가 들어 있다. 그 경로를 파트 이름으로
  // 실어 보내야 서버가 `sub/part.k` 를 그대로 저장한다 — 눕히면 산출물의 `*INCLUDE sub/part.k`
  // 가 가리킬 곳이 없어지고, LS-DYNA 는 인클루드를 따라가므로 거기서 깨진다.
  for (const f of files) fd.append('files', f, f.webkitRelativePath || f.name)
  const { data } = await api.post(`/sessions/${sessionId}/files`, fd, progressOpts(opts))
  return unwrap<SessionFile[]>(data)
}

// 이월 파생(DF-RL1) — plan.json 과 동반 파일을 한 요청에(multipart). 이름은 계획 files 표 그대로 — 서버가 지문 · 크기를 대조한다.
// 옵션은 비우면 바이너리 기본값(refuse)이다. 같은 열쇠(앞 세션 · 계획 · 옵션)면 서버가 앞 파생을 돌려준다(created false).
export type DeriveOpts = { rebind?: 'refuse' | 'geometric'; shared_nodes?: 'refuse' | 'follow'; new_part_contacts?: 'report' | 'inherit'; new_part_velocity?: 'report' | 'inherit'; dev_rev?: string; name?: string }
export async function deriveSession(sessionId: string, plan: File, companions: File[], opts: DeriveOpts = {}): Promise<DeriveResult> {
  const fd = new FormData()
  fd.append('plan', plan, 'plan.json')
  for (const f of companions) fd.append('files', f, f.name)
  for (const [k, v] of Object.entries(opts)) if (v) fd.append(k, v)
  const { data } = await api.post(`/sessions/${sessionId}/derive`, fd)
  return unwrap<DeriveResult>(data)
}
export async function sessionLineage(sessionId: string, view: SessionLineage['view'] = 'summary', cursor?: string | null): Promise<SessionLineage> {
  const { data } = await api.get(`/sessions/${sessionId}/lineage`, { params: { view, cursor: cursor || undefined } })
  return unwrap<SessionLineage>(data)
}

// 세트 상세 — 구성(setconfig/1)과 켠 자리의 묶음(setdetail/1 zip)으로 원본 덱에서 켠 덱을 짓는다. 고를 것이 있으면 422 choice_needed 와 needs
export async function buildSetDeck(sessionId: string, config: File, bundles: File[], choices: SetDeckChoices, name?: string): Promise<SetDeckBuilt> {
  const fd = new FormData()
  fd.append('config', config, config.name)
  for (const f of bundles) fd.append('bundles', f, f.name)
  fd.append('choices', JSON.stringify(choices))
  if (name) fd.append('name', name)
  const { data } = await api.post(`/sessions/${sessionId}/set-deck`, fd)
  return unwrap<SetDeckBuilt>(data)
}
export async function getSetDeck(sessionId: string): Promise<SetDeckLook> {
  const { data } = await api.get(`/sessions/${sessionId}/set-deck`)
  return unwrap<SetDeckLook>(data)
}

// 일괄 덱(DF-RL4 · 5 플랫폼 몫) — 변수 후보 읽기(20 줄 쪽) · 일괄 짓기 잡 · 후보를 세션으로 올리기
export type VariantCandidate = { name: string; kind: string; target: string; param: string; unit: string | null; baseline: unknown; title: string | null }
export async function variantCandidates(sessionId: string, fileId: number, cursor?: string | null) {
  const { data } = await api.get(`/sessions/${sessionId}/files/${fileId}/variant-candidates`, { params: { cursor: cursor || undefined } })
  return unwrap<{ file_id: number; filename: string; items: VariantCandidate[]; total: number; next_cursor: string | null }>(data)
}
export async function submitVariants(sessionId: string, body: { model: string; variables: Record<string, unknown>[]; candidates: Record<string, unknown>[]; bases?: string[] }): Promise<Job> {
  const { data } = await api.post(`/sessions/${sessionId}/variants`, body)
  return unwrap<Job>(data)
}
export async function promoteVariant(sessionId: string, fileId: number, name?: string) {
  const { data } = await api.post(`/sessions/${sessionId}/variants/${fileId}/promote`, name ? { name } : {})
  return unwrap<{ session_id: string; created: boolean; fingerprint: string }>(data)
}
/** 세션의 JSON 파일(보고 따위)을 읽어 풀기 — 내려받기 길 그대로. */
export async function sessionJsonFile<T = unknown>(sessionId: string, fileId: number): Promise<T> {
  const res = await api.get(`/sessions/${sessionId}/files/${fileId}/download`, { responseType: 'text' })
  return JSON.parse(res.data as string) as T
}

export type IncludeStatus = { ok: boolean; missing_by_file: Record<string, { missing: string[]; satisfied: string[] }> }
// 덱이 정의되지 않은 것을 가리키나 (P1-5). `grade` 가 게이트를 가른다 — `certain` 만 잡 제출을 막는다.
export type RefDangling = {
  count: number
  grade: 'certain' | 'uncertain'
  damaged: number
  top: { line: number; keyword: string; what: string }[]
  unread_includes: string[]
}
export async function getIncludeStatus(sessionId: string): Promise<IncludeStatus> {
  const { data } = await api.get(`/sessions/${sessionId}/includes`)
  return unwrap<IncludeStatus>(data)
}
export async function listFiles(sessionId: string): Promise<SessionFile[]> {
  const { data } = await api.get(`/sessions/${sessionId}/files`)
  return unwrap<SessionFile[]>(data)
}
export async function deleteFile(sessionId: string, fileId: number): Promise<void> {
  await api.delete(`/sessions/${sessionId}/files/${fileId}`)
}
export async function extractConnectivity(
  sessionId: string, fileId: number, detect = true,
): Promise<ModelMeta> {
  const { data } = await api.post(
    `/sessions/${sessionId}/files/${fileId}/connectivity?detect=${detect}`,
  )
  return unwrap<ModelMeta>(data)
}
/** 한 번 쓰는 짧은 주소로 브라우저가 직접 흘려 받는다 — 예전처럼 통째로 메모리 blob 을 만들지 않는다(수백 MB 덱이면 탭이 그만큼
 *  먹고 다 받기 전에는 내려받기 표시도 없었다). 주소는 60초 · 한 번(백엔드 app/shared/download_links.py).
 *
 * 받기는 같은 원천의 숨은 iframe 으로 연다 — 받기가 시작되면(Content-Disposition: attachment) 틀에 문서가 그려지지 않아 load 가 오지 않고,
 * 실패면 서버가 작은 오류 HTML(#dl-error)을 그려 load 가 온다. 그 글을 onFail 로 넘긴다(예전엔 <a download> 라 실패가 브라우저 내려받기
 * 표시에만 남고 화면은 말이 없었다 — 검토 12-04). 틀은 늦게 걷는다 — 받는 중에 걷어도 받기는 이어진다(chromium 12-04 잼).
 *
 * 틀은 sandbox="allow-same-origin allow-downloads" 로 연다 — 스크립트는 못 돌고(allow-scripts 없음) 같은 원천은 남아 실패 글을 읽으며 받기는
 * 된다. 지금 /dl 이 내는 것은 첨부 · zip · 이스케이프한 오류 HTML 뿐이지만, 나중에 미리보기 꼴의 inline 응답이 생겨도 남이 올린 HTML 이 이
 * 틀(콘솔과 같은 원천)에서 돌지 않게 굳힌다(보안 검토 R6 · 사용자 결정 12-12). allow-scripts 를 함께 주면 sandbox 가 뜻이 없어진다 — 주지 않는다. */
type DownloadLink = { path: string; filename: string; expires_in: number }
export type DownloadFail = (message: string) => void
const FRAME_KEEP_MS = 120_000
export function followLink(link: Pick<DownloadLink, 'path'>, onFail?: DownloadFail): void {
  const f = document.createElement('iframe')
  f.setAttribute('sandbox', 'allow-same-origin allow-downloads')   // 주소를 열기 전에 — sandbox 는 틀이 문서를 받을 때 정해진다
  f.hidden = true
  f.setAttribute('aria-hidden', 'true')
  f.tabIndex = -1
  const t = window.setTimeout(() => f.remove(), FRAME_KEEP_MS)
  f.addEventListener('load', () => {
    let text = ''
    try {
      const doc = f.contentDocument
      if (!doc || doc.URL === 'about:blank') return            // 빈 처음 문서 — 실패가 아니다
      text = (doc.getElementById('dl-error')?.textContent ?? doc.body?.textContent ?? '').trim()
    } catch { /* 다른 원천의 문서(프록시 오류 등) — 글을 못 읽는다 */ }
    window.clearTimeout(t)
    f.remove()
    onFail?.(`내려받기가 실패했습니다${text ? ` — ${text.slice(0, 300)}` : ''}`)
  })
  f.src = `${api.defaults.baseURL}${link.path}`
  document.body.appendChild(f)
}
export async function downloadFile(sessionId: string, fileId: number, onFail?: DownloadFail): Promise<void> {
  const { data } = await api.post(`/sessions/${sessionId}/files/${fileId}/link`)
  followLink(unwrap<DownloadLink>(data), onFail)
}
/** 작업 산출 전부를 zip 하나로(서버가 묶는다) — 같은 한 번 쓰는 주소. 산출이 없으면 409. */
export async function downloadJobOutputs(jobId: string, onFail?: DownloadFail): Promise<void> {
  const { data } = await api.post(`/jobs/${jobId}/outputs/link`)
  followLink(unwrap<DownloadLink>(data), onFail)
}

// operations
export async function listOperations(): Promise<OperationSummary[]> {
  const { data } = await api.get('/operations')
  return unwrap<OperationSummary[]>(data)
}
export async function getOperation(op: string): Promise<OperationDetail> {
  const { data } = await api.get(`/operations/${op}`)
  return unwrap<OperationDetail>(data)
}

// stcx (전각도 낙하) — 2026-10-14 부터 **프리셋이라는 개념이 없다.** 제출이
// SmartTwinMCP 로 옮겨지면서 각도는 방향 수(num_directions)로만 정한다. 그래서 이
// 엔드포인트는 빈 목록과 **사유**를 돌려준다(빈 목록만 주면 "없다" 처럼 보인다).
// ⚠ 이 함수는 지금 **부르는 곳이 없다**(제출 전부터 그랬다).
export interface StcxOptions {
  available: boolean
  presets: string[]
  catalog: string
  reason?: string
  detail?: string
}
export async function getStcxOptions(): Promise<StcxOptions> {
  const { data } = await api.get('/stcx/options')
  return unwrap<StcxOptions>(data)
}

// 기능 스위치 — 포탈이 앱 `.env` 로 내려 주는 값의 **판정 결과**다(판정은 서버 한 곳에서).
// ★화면이 이것으로 숨긴다. 꺼짐과 고장을 같은 모양으로 만들지 않는다 — 꺼짐은 사유가 있다.
export interface OntologyState {
  enabled: boolean
  source: 'option' | 'inferred'
  reason: string
  missing: string[]
}
export async function ontologyState(): Promise<OntologyState> {
  const { data } = await api.get('/system/capabilities')
  const caps = unwrap<{ ontology?: OntologyState }>(data)
  // 서버가 아직 이 칸을 안 주는 판(배포 전)이면 **켜진 것으로 치지 않는다** — 없는 기능을
  // 보여 주면 누르는 사람이 409 를 본다.
  return caps.ontology ?? { enabled: false, source: 'inferred', reason: '서버가 상태를 주지 않습니다(배포 전일 수 있습니다)', missing: [] }
}

// 온톨로지 — 과제 거울과 개발 개정. **과제는 읽기만**이다(정본은 허브).
export interface TaskMirror {
  key: string; label: string; status: string; deleted: boolean
  properties: Record<string, unknown>; updated_at: string | null
}
export interface TaskListOut {
  items: TaskMirror[]
  sync_enabled: boolean
  last_status: string | null
  last_error: string | null
  last_run_at: string | null
  /** 목록이 빈 **이유**. 빈 목록만 주면 「과제가 없다」로 읽히는데 실제로는 물어보지도 못한 것이다. */
  reason: string | null
}
export async function listTasks(q?: string, limit = 100): Promise<TaskListOut> {
  const { data } = await api.get('/ontology/tasks', { params: { q: q || undefined, limit } })
  return unwrap<TaskListOut>(data)
}

export interface RevisionRow {
  key: string; code: string | null; phase: string | null; round: string | null
  rev_seq: number | null; rev_source: string | null; status: string | null
  decided_by: string | null; decided_at: string | null
  model: string | null; supersedes: string | null; reports: string[]
}
export async function taskRevisions(taskKey: string): Promise<{ task: string; revisions: RevisionRow[] }> {
  const { data } = await api.get(`/ontology/tasks/${encodeURIComponent(taskKey)}/revisions`)
  return unwrap<{ task: string; revisions: RevisionRow[] }>(data)
}

export interface RevisionCandidate {
  code: string; source: string; evidence: string; valid: boolean
  why?: string; phase?: string; round?: string | null; rev_seq?: number
}
export interface TaskCandidate { key: string; label: string; why: string }
/** 과제 하나의 허브 처지 — 합쳐짐(관리자가 옮긴다) · 사라짐(사용 안 함) · 그만 씀 · 안 보이게 됨 · 옛 식별자. */
export interface TaskState {
  key: string
  label?: string
  state: 'active' | 'deprecated' | 'merged' | 'moved' | 'gone' | 'hidden' | 'renamed' | 'unknown'
  merged_into?: string
  /** 허브가 이 과제를 다른 타입으로 옮겼으면 간 곳(같은 key) — 키트 11-28 */
  moved_to?: string
  /** 합쳐진 곳을 끝까지 따라간 것(B 가 다시 바뀌었거나 합쳐졌으면 그 끝) */
  into?: string
  into_label?: string | null
  into_active?: boolean
  now?: string
}
export interface ReportRevisionOut {
  report_id: string
  eng_meta: Record<string, unknown>
  free_task: string
  resolved_task: string | null
  resolved_how: string | null
  /** 이어진 개정(없으면 null) — 그 개정이 가리키는 과제와 함께 */
  /** source — 이 리포트의 선을 누가 이었나. manual 사람 · rule 기계(이름이 허브 과제 하나로 풀렸다 — 반입 · 메타 고침 · 받기 뒤 ·
   *  일괄 적용 · 끊은 기록을 지운 뒤) · eng_meta 기계(허브가 모르는 이름을, 기능이 꺼져 있던 때에는 어느 이름이든, 수동 메타 글자
   *  그대로). 누가 이었는지 적지 않던 때의 옛 선은 그 판이 사람 판이면 manual(서버가 그 선을 사람 선으로 지키는 판정과 같다),
   *  아니면 null. 기계가 지은 판에 사람이 확정하면 그 판의 다른 옛 선은 그때 eng_meta 가 된다(남이 확정했다고 내 선이 manual 이
   *  되지 않는다 — 11-15). 선을 이을 때 찍은 표시다 — 이름이 풀리는 그 판에 이미 이어져 있던 선은 다시 찍지 않아 옛 표시(eng_meta ·
   *  manual · null)가 그대로다(지금은 허브 과제로 풀리는 이름인데 eng_meta 일 수 있다) */
  linked: { key: string; task: string; code: string; source?: string | null } | null
  /** 사람이 연결을 끊은 기록(11-11) — 있으면 자동 잇기 · 수동 메타 고침이 다시 잇지 않는다 */
  unlinked?: { by: string; at: string | null; was: string[] } | null
  task_state: TaskState | null
  /** 비어 있지 않으면 수동 메타와 이어진 개정이 **다르다**. 서버는 조용히 맞추지 않는다 —
   *  화면이 보여 주고 사람이 고른다. `renamed` · `merged` 는 잘못이 아니다(수동 메타가 옛 이름).
   *  「다르다」 는 글자가 아니라 판정으로 가른다 — 과제코드 · 별칭으로 적힌 이름이 풀리는 과제의 판에 이어져 있으면 null 이다(11-12). */
  mismatch: { kind: 'differs' | 'eng_meta_missing' | 'renamed' | 'merged'; linked: string; eng_meta?: string; said: string } | null
  candidates: RevisionCandidate[]
  task_candidates: TaskCandidate[]
  /** 글자 그대로 맞는 과제가 둘 이상(원천이 엇갈린다) — 잇지 않고 후보로 둔다 */
  ambiguous?: boolean
  /** 사람이 붙인 별칭의 끝(과제)이 거울에 없다(지워짐 · 받은 적 없음 · 옮김 — 합쳐진 과제는 합친 곳으로 따라가 여기 오지 않는다) —
   *  그 별칭으로는 허브 과제에 잇지 않았다(재검토 11-12). 그 끝은 task_candidates 에 까닭과 함께 온다. 그 별칭만 맞는 이름이면
   *  리포트는 글자 그대로의 판에 있을 수 있다(source 가 eng_meta) */
  alias_missing?: string | null
}
export async function reportRevision(reportId: string, taskKey?: string): Promise<ReportRevisionOut> {
  const { data } = await api.get(`/reports/${reportId}/revision`, { params: { task_key: taskKey || undefined } })
  return unwrap<ReportRevisionOut>(data)
}
export interface RevisionCompareRow extends RevisionRow {
  n_reports: number
  /** ★안 잰 것은 `null` 이고 **0 이 아니다** — 0 은 「쟀는데 0」 으로 읽힌다. */
  worst_stress: number | null
  worst_g: number | null
  max_severity: string | null
  n_cases: number
  /** 그 판의 **몇 건에서** 최악값을 모았나. 한 건과 열 건의 최악값은 같은 뜻이 아니다. */
  measured_from: number
  missing_reports: string[]
  /** 앞 판 대비 변화. **양쪽에 값이 있을 때만** 온다. */
  d_worst_stress: number | null
}
/** scope — readable 이면 리포트 줄 · 수치가 이 사람이 읽을 수 있는 리포트만으로 센 것이다(사용자 결정 11-11) */
export async function compareTaskRevisions(taskKey: string): Promise<{ task: string; revisions: RevisionCompareRow[]; note?: string; scope?: 'all' | 'readable' }> {
  const { data } = await api.get(`/ontology/tasks/${encodeURIComponent(taskKey)}/compare`)
  return unwrap<{ task: string; revisions: RevisionCompareRow[]; note?: string; scope?: 'all' | 'readable' }>(data)
}
export async function unlinkReportRevision(reportId: string): Promise<{ was: string[]; detail: string }> {
  const { data } = await api.delete(`/reports/${reportId}/revision`)
  return unwrap<{ was: string[]; detail: string }>(data)
}
/** 사람이 끊은 기록을 지운다 — 지운 뒤 그 리포트의 자동 잇기를 한 번 돈다(task_links) */
export async function clearReportUnlink(reportId: string): Promise<{ was: string[]; detail: string; task_links?: Record<string, unknown> }> {
  const { data } = await api.delete(`/reports/${reportId}/revision/unlinked`)
  return unwrap<{ was: string[]; detail: string; task_links?: Record<string, unknown> }>(data)
}

// 허브 받기 · 받은 것 보기(SP 받는 쪽 — 키트 2026-11-03). **고치는 길은 없다**(정본은 허브) — 쓰는 것은 받기 실행과
// 합친 과제 옮기기(우리 개정 · 별칭)뿐이고 둘 다 관리자다.
export interface ObjectCounts { total: number; active: number; deprecated: number; inactive: number; hidden: number }
export interface SyncRun {
  id: number
  started_at: string
  finished_at: string | null
  mode: 'normal' | 'full'
  allow_shrink: boolean
  trigger: string
  /** 결과는 셋(키트 규칙 16) — running 은 아직 안 끝난 것 */
  result: 'running' | 'ok' | 'needs_check' | 'failed'
  revision: string | null
  counts: { types?: Record<string, Record<string, number>>; relations?: Record<string, Record<string, number>>; skipped?: string[] }
  /** 사유 줄 · 오류 글은 시스템 관리자에게만 — 일반 사용자에게는 빈 목록 · null(사유 수는 problem_count) */
  problems: string[]
  problem_count?: number
  notes: string[]
  error: string | null
  requested_by?: string
}
export interface OntologySyncOut {
  /** 허브 주소 · 토큰 · 간격이 다 있나(받기 자체가 켜졌나) */
  enabled: boolean
  types: { type_slug: string; objects_as_of: string | null; relations_as_of: string | null; last_run_at: string | null
           last_status: string | null; last_error: string | null; objects: number
           /** 멈춘 타입(SRC-11) — 받을 타입 밖(not_in_list)이거나 카탈로그에 없어(not_published) 더 받지 않는다 */
           stopped?: boolean; stopped_why?: string | null }[]
  /** 지금 상태에서 본 문제(멈춘 타입 등) — 마지막 실행의 problems 와 따로다 */
  problems?: string[]
  object_states: Record<string, ObjectCounts>
  last_run: SyncRun | null
  catalog: { revision: string; received_at: string; system: string | null; types: number } | null
  full_every_days: number
  merged_waiting: number
}
export async function ontologySync(): Promise<OntologySyncOut> {
  return unwrap<OntologySyncOut>((await api.get('/ontology/sync')).data)
}
export async function ontologySyncRuns(limit = 10): Promise<SyncRun[]> {
  return unwrap<SyncRun[]>((await api.get('/ontology/sync/runs', { params: { limit } })).data)
}
export async function runOntologySync(opts: { full?: boolean; allowShrink?: boolean } = {}): Promise<
  { result: string; problems?: string[]; notes?: string[]; error?: string | null; detail?: string }> {
  const { data } = await api.post('/ontology/sync', null, {
    params: { full: opts.full || undefined, allow_shrink: opts.allowShrink || undefined } })
  return unwrap(data)
}
export interface MergedTask {
  key: string; label: string; merged_into: string | null; into: string; into_label: string | null; into_active: boolean
  /** 다른 타입으로 옮겨졌으면 간 곳 — 한 번 눌러 옮기지 않는다(movable false) */
  moved_to?: string | null; movable?: boolean
  revisions: string[]; reports: number; aliases: number
}
export async function mergedTasks(): Promise<MergedTask[]> {
  return unwrap<MergedTask[]>((await api.get('/ontology/merged-tasks')).data)
}
export async function moveMergedTask(key: string, note = ''): Promise<{
  from: string; to: string; revisions: number; collapsed: number; reports: number; aliases: number; dropped: string[] }> {
  const { data } = await api.post(`/ontology/merged-tasks/${encodeURIComponent(key)}/move`, { note })
  return unwrap(data)
}
export interface OntoTypeOut {
  slug: string; label: string; description: string
  /** hub(허브 카탈로그) · dynaforge(우리 것) · null(정의 없이 행만 있다) */
  source: string | null
  catalog_revision: string | null
  properties: { key: string; label?: string; data_type?: string; unit?: string; ref_type_slug?: string }[]
  relations: string[]
  counts: Partial<ObjectCounts>
}
export interface OntoRelationTypeOut { slug: string; label: string; inverse_label: string; src: string[]; dst: string[]; source: string }
export async function ontologyTypes(): Promise<{ types: OntoTypeOut[]; relation_types: OntoRelationTypeOut[] }> {
  return unwrap((await api.get('/ontology/types')).data)
}
export type OntoState = 'all' | 'active' | 'deprecated' | 'inactive'
export interface OntoObjectRow {
  type: string; key: string; label: string; status: string; active: boolean; hidden: boolean
  merged_into: string | null; moved_to?: string | null; source: string; updated_at: string | null; synced_at: string
}
export async function ontologyObjects(p: { type: string; q?: string; state?: OntoState; limit?: number; offset?: number }):
  Promise<{ type: string; total: number; offset: number; items: OntoObjectRow[] }> {
  return unwrap((await api.get('/ontology/objects', { params: { ...p, q: p.q || undefined } })).data)
}
export interface OntoEdge {
  relation: string; type: string; key: string; label: string | null; source: string
  evidence_note: string | null; updated_at: string | null
}
export interface OntoObjectOut {
  object: (OntoObjectRow & { properties: Record<string, unknown>; previous_keys: string[] }) | null
  /** 옛 식별자로 물었을 때 — 지금 key */
  renamed_to?: string
  merged_into_now?: string | null
  out: OntoEdge[]
  in: OntoEdge[]
  /** readable 이면 끝이 리포트인 선은 읽을 수 있는 리포트만 */
  scope?: 'all' | 'readable'
  previous: string[]
}
export async function ontologyObject(type: string, key: string): Promise<OntoObjectOut> {
  return unwrap((await api.get(`/ontology/objects/${encodeURIComponent(type)}/${encodeURIComponent(key)}`)).data)
}

export async function setReportRevision(reportId: string, body: {
  task_key: string; code: string; model_key?: string; supersedes?: string; note?: string
}): Promise<{ key: string; rev_seq: number; task_unverified: boolean; detail: string }> {
  const { data } = await api.put(`/reports/${reportId}/revision`, body)
  return unwrap<{ key: string; rev_seq: number; task_unverified: boolean; detail: string }>(data)
}

// jobs
export async function createJob(sessionId: string, operation: string, args: Record<string, unknown>): Promise<Job> {
  const { data } = await api.post(`/sessions/${sessionId}/jobs`, { operation, args })
  return unwrap<Job>(data)
}
// 세션의 작업 이력 한 쪽 — total 로 쪽 넘김(최신순)
export async function listSessionJobs(sessionId: string, p: { limit?: number; offset?: number } = {}): Promise<Page<Job>> {
  const { data } = await api.get(`/sessions/${sessionId}/jobs`, { params: { limit: p.limit ?? 20, offset: p.offset ?? 0 } })
  return unwrap<Page<Job>>(data)
}
export async function getJob(jobId: string): Promise<Job> {
  const { data } = await api.get(`/jobs/${jobId}`)
  return unwrap<Job>(data)
}
export async function getJobLogs(jobId: string): Promise<string> {
  const { data } = await api.get(`/jobs/${jobId}/logs`, { responseType: 'text' })
  return data as string
}
/** 진단 요약(클립보드용)과 본문. `deckLines` 를 켜면 에러가 가리킨 덱 줄이 함께 담긴다 —
 *  고객 모델이 IP 라 기본은 담지 않는다. */
export async function getJobDiagnostics(
  jobId: string, deckLines = false,
): Promise<{ diagnostic: unknown; summary: string }> {
  const { data } = await api.get(`/jobs/${jobId}/diagnostics`, { params: { deck_lines: deckLines } })
  return unwrap<{ diagnostic: unknown; summary: string }>(data)
}
/** 진단 전문 .zip. 기존 downloadFile 과 같은 Blob 선례를 따른다. */
export async function downloadJobDiagnostics(jobId: string, deckLines = false): Promise<void> {
  const res = await api.get(`/jobs/${jobId}/diagnostics.zip`, {
    params: { deck_lines: deckLines }, responseType: 'blob',
  })
  const url = URL.createObjectURL(res.data as Blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `koorm-diag-${jobId}.zip`
  a.click()
  URL.revokeObjectURL(url)
}
export async function getJobOutputs(jobId: string): Promise<SessionFile[]> {
  const { data } = await api.get(`/jobs/${jobId}/outputs`)
  return unwrap<SessionFile[]>(data)
}
export async function cancelJob(jobId: string): Promise<void> {
  await api.post(`/jobs/${jobId}/cancel`)
}

// reports (낙하/충격 리포트 인제스트·분석)
export async function listReports(sessionId: string): Promise<ReportListItem[]> {
  const { data } = await api.get(`/sessions/${sessionId}/reports`)
  return unwrap<ReportListItem[]>(data)
}
export async function ingestReport(sessionId: string, file: File, kind?: string, opts?: UploadOpts): Promise<Report> {
  const fd = new FormData()
  fd.append('file', file)
  if (kind) fd.append('kind', kind)
  const { data } = await api.post(`/sessions/${sessionId}/reports`, fd, progressOpts(opts))
  return unwrap<Report>(data)
}
/** 원샷 반입 — 리포트+K파일(+scenario)을 한 호출로. .gz 가능(서버가 해제). */
export interface ReportIntakeResult {
  session_id: string; report_id: string; kfile_id: number | null
  source_kfile_id: number | null; kind: ReportKind; n_cases: number; label: string | null
  /** 캠페인 런으로 받았을 때(campaign_id · run_key) — received(새로 받음) · skipped(같은 내용을 이미 가져 건너뜀 · 다른 칸은 비어 온다) */
  campaign_id?: string; run_key?: string; ingest_state?: 'received' | 'skipped'; content_sha256?: string
}
export async function reportIntake(opts: {
  file: File; kfile?: File | null; scenario?: File | null; session_id?: string; session_name?: string;
  kind?: string; label?: string; project?: string; dev_rev?: string; variation?: string; doe?: string; focus?: string;
  /** 캠페인 런의 것으로 받는다 — 둘은 함께 보낸다(런 목록에 있는 run_key) */
  campaign_id?: string; run_key?: string;
}, up?: UploadOpts): Promise<ReportIntakeResult> {
  const fd = new FormData()
  fd.append('file', opts.file)
  if (opts.kfile) fd.append('kfile', opts.kfile)
  if (opts.scenario) fd.append('scenario', opts.scenario)
  for (const k of ['session_id', 'session_name', 'kind', 'label', 'project', 'dev_rev', 'variation', 'doe', 'focus', 'campaign_id', 'run_key'] as const) {
    const v = opts[k]
    if (v) fd.append(k, v)
  }
  const { data } = await api.post('/reports/intake', fd, progressOpts(up))
  return unwrap<ReportIntakeResult>(data)
}
export async function getReport(reportId: string): Promise<Report> {
  const { data } = await api.get(`/reports/${reportId}`)
  return unwrap<Report>(data)
}
export async function reportHeadline(reportId: string): Promise<ReportHeadline> {
  const { data } = await api.get(`/reports/${reportId}/headline`)
  return unwrap<ReportHeadline>(data)
}
export async function compareReports(ids: string[]): Promise<ReportComparison> {
  const { data } = await api.get('/reports/compare', { params: { ids: ids.join(',') } })
  return unwrap<ReportComparison>(data)
}
export async function getReportCase(reportId: string, caseKey: string): Promise<ReportCase> {
  const { data } = await api.get(`/reports/${reportId}/cases/${encodeURIComponent(caseKey)}`)
  return unwrap<ReportCase>(data)
}

/** 리포트에 실은 해석 온톨로지(후처리 꾸러미를 캠페인 수준으로 — 사용자 결정 10-31 (가)). 칸 이름은 어휘 dynaforge-cae 그대로다. */
export interface CaePart {
  key: string; label: string; part_id?: number; severity?: string
  min_safety_factor?: number; safety_factor_complete?: boolean; worst_von_mises?: number; worst_g?: number
  worst_von_mises_run_case?: string; worst_von_mises_run_identity?: Record<string, unknown>
}
export interface CaeLoadPath {
  key: string; label: string; part_a_name?: string | null; part_b_name?: string | null
  n_runs_engaged?: number; engage_ratio?: number; impulse_max?: number; peak_force_max?: number
}
export interface CaeSummary {
  vocabulary?: { version?: string; sha256?: string }; file?: string; units?: string | null
  producer?: { tool?: string; adapter?: string; version?: string } | null
  runs?: { package: number; matched: number; missing: string[] }; warnings?: string[]; loaded_at?: string
}
/** 코어 다리(core-link SRC-08)의 선 하나 — 해석 객체(파트 · 소견 · 캠페인) → 코어 객체(부품 · 고장모드 · 해석 방법).
 *  basis rule — 부르는 글이 살아 있는 코어 객체 하나와 글자 그대로 맞아 저절로 섰다 · human — 사람이 확정했다(다시 붙여도 남는다).
 *  decided_by 는 리포트 주인 · 본인 · 시스템 관리자에게만 이메일 그대로, 그 밖에는 이름 · 가린 이메일이다(F-09). */
/** 다리 선 — 사람 선의 메모(note)는 그 메모를 쓴 사람(note_by) · 시스템 관리자만 받는다(그 밖에는 note 없이 note_hidden: true).
 *  dst_state — 코어 끝이 살아 있지 않을 때의 처지(과제 task_state 와 같은 낱말 — merged · moved · gone · hidden · renamed · unknown,
 *  살아 있으면 null). 그런 끝의 사람 선은 지우지 않고 남는다.
 *  src_label — 지금 보이는 이름(해석 객체의 label), confirmed_label — 사람 선을 확정할 때 남긴 부르는 글(규칙 선은 null).
 *  matched_from — 규칙 선이 부르는 글을 해석 객체의 어느 칸에서 가져왔나(소견 indicates 선만 — failure_mode · title, 사람 선은 없다). */
export interface CaeBridgeLine {
  relation: string; basis: 'rule' | 'human'; src_type: string; src_key: string; src_label?: string | null
  confirmed_label?: string | null
  dst_type: string; dst_key: string; dst_label?: string | null; dst_active?: boolean; dst_deprecated?: boolean
  dst_state?: string | null
  matched_by?: string; matched_text?: string; matched_from?: string
  decided_by?: string; decided_at?: string; note?: string
  note_by?: string; note_hidden?: boolean
  renamed_from?: string
}
/** 후보 — 정확히 하나로 안 맞은 해석 객체와 고를 코어 객체(선이 아니다 — 사람이 확정한다). more 는 목록 밖에 더 있는 수. */
export interface CaeBridgeCandidate {
  src_type: string; src_key: string; src_label?: string | null; name: string; relation: string; dst_type: string
  // dst_state — 우리 별칭의 끝이 따라갈 곳 없이 사라졌을 때만(gone · unknown · moved …, 합친 곳도 살아 있지 않으면 그 끝의 처지
  // merged — 까닭 why 가 합친 곳과 그 처지를 댄다) — 그 짝은 확정할 수 없다(서버 422)
  options: { key: string; label: string; why: string; dst_state?: string }[]; more?: number
}
/** 다리 셈 — rule · human · stale · renamed 는 선 수, candidates · unmatched · unnamed 는 선이 없는 해석 객체 수. */
export interface CaeBridgeCounts {
  rule: number; human: number; stale: number; renamed: number; candidates: number; unmatched: number; unnamed: number
  notes?: string[]; computed_at?: string
}
export type CaeBridges =
  | { error: string }
  | {
      rule: string; counts: CaeBridgeCounts; lines: CaeBridgeLine[]; stale: CaeBridgeLine[]; candidates: CaeBridgeCandidate[]
      unmatched: Record<string, string[]>; unnamed: Record<string, string[]>; drift?: { note: string } & Record<string, unknown>
    }
export type CaeView =
  // can_edit_bridges — 부른 사람이 사람 선을 확정 · 지울 수 있나(리포트 주인 · 시스템 관리자). 단추를 그릴지 정한다(서버는 그대로 403)
  | { report_id: string; loaded: false; why: string; can_edit_bridges?: boolean }
  | {
      report_id: string; loaded: true; summary: CaeSummary
      campaign: { label: string; values_normalized?: boolean; unit_system?: string; unit_note?: string } | null
      parts: CaePart[]; load_paths: CaeLoadPath[]; contacts: unknown[]; findings: unknown[]; hotspots: unknown[]
      bridges?: CaeBridges; can_edit_bridges?: boolean
    }
export async function reportCae(reportId: string): Promise<CaeView> {
  const { data } = await api.get(`/reports/${reportId}/cae`)
  return unwrap<CaeView>(data)
}
/** 사람 선을 확정한다 — 리포트 주인 · 시스템 관리자(같은 소속 읽기는 403). 후보의 짝이든 타입이 맞는 아무 짝이든 된다.
 *  거절 — 해석 객체 없음 · 리포트가 그사이 지워짐 404 · 타입 · 거울 · 사용 안 함 422 · 다대일인데 다른 사람 선이 이미 있음 409(먼저 지운다). */
export interface CaeBridgeConfirmed {
  ok: true; already: boolean; line: CaeBridgeLine; bridges: CaeBridgeCounts | null
  promoted_rule?: boolean; replaced_rule?: string[]; relabeled?: { was: string; now: string }
}
export async function confirmCaeBridge(
  reportId: string, body: { src_key: string; dst_key: string; dst_type?: string; relation?: string; note?: string },
): Promise<CaeBridgeConfirmed> {
  const { data } = await api.post(`/reports/${reportId}/cae/bridges`, body)
  return unwrap<CaeBridgeConfirmed>(data)
}
/** 사람 선을 지운다(끊긴 사람 선도) — 리포트 주인 · 시스템 관리자. 규칙 선은 지우지 않는다(409), 없는 선은 404. */
export interface CaeBridgeRemoved { ok: true; was: Partial<CaeBridgeLine>; was_stale: boolean; bridges: CaeBridgeCounts }
export async function removeCaeBridge(reportId: string, srcKey: string, dstKey: string): Promise<CaeBridgeRemoved> {
  const { data } = await api.delete(`/reports/${reportId}/cae/bridges`, { params: { src_key: srcKey, dst_key: dstKey } })
  return unwrap<CaeBridgeRemoved>(data)
}
/** 꾸러미(<리포트 이름>.ontology.json)를 싣는다 — 소유자만. 짝이 안 맞으면 422(아무것도 안 바뀐다). */
export async function attachCae(reportId: string, file: File): Promise<CaeSummary & { already: boolean }> {
  const fd = new FormData()
  fd.append('file', file)
  const { data } = await api.post(`/reports/${reportId}/cae`, fd)
  return unwrap<CaeSummary & { already: boolean }>(data)
}
/** 리포트에 붙이는 묶음(zip) — 브라우저 파일(file) 또는 먼저 올린 세션 파일(fileId) 하나. 소유자만 · 계약에 안 맞으면 422(아무것도 안 바뀐다). */
export type AttachSource = { file: File } | { fileId: number }
function attachForm(src: AttachSource): FormData {
  const fd = new FormData()
  if ('file' in src) fd.append('file', src.file)
  else fd.append('file_id', String(src.fileId))
  return fd
}
export interface CadAttached { key: string; already: boolean; stored: number; n_parts: number; replaced: string | null; warnings: string[] }
export interface RenderAttached { render_id: string; ok: boolean; already: boolean; stored: number; media_total: number; warnings: string[] }
/** StepForge fe_cad 묶음(MCP attach_cad 와 같은 REST) — 리포트 하나에 묶음 하나(다른 열쇠면 갈아 끼운다) */
export async function attachReportCad(reportId: string, src: AttachSource, opts?: UploadOpts): Promise<CadAttached> {
  return unwrap<CadAttached>((await api.post(`/reports/${reportId}/cad`, attachForm(src), progressOpts(opts))).data)
}
/** SceneForge 렌더 결과(MCP attach_render 와 같은 REST) — 미디어를 지우지 않고 더한다(같은 render_id 는 그대로) */
export async function attachReportRender(reportId: string, src: AttachSource, opts?: UploadOpts): Promise<RenderAttached> {
  return unwrap<RenderAttached>((await api.post(`/reports/${reportId}/renders`, attachForm(src), progressOpts(opts))).data)
}
/** 세션 파일을 바이트로 — glb 처럼 화면이 직접 읽는 파일(인증 헤더가 필요해 직접 받는다). */
export async function sessionFileBytes(sessionId: string, fileId: number): Promise<ArrayBuffer> {
  const res = await api.get(`/sessions/${sessionId}/files/${fileId}/download`, { responseType: 'arraybuffer' })
  return res.data as ArrayBuffer
}
export async function listReportCases(
  reportId: string, sort = 'max_stress', order = 'desc', limit = 20,
): Promise<ReportCase[]> {
  const { data } = await api.get(`/reports/${reportId}/cases`, { params: { sort, order, limit } })
  return unwrap<ReportCase[]>(data)
}
export async function publishReportToDatahub(
  reportId: string, body: { project: string; stage: string; variation?: string; doe?: string; unit?: string; title?: string },
): Promise<{ record_id: string; view: string }> {
  const { data } = await api.post(`/reports/${reportId}/publish-datahub`, body)
  return unwrap<{ record_id: string; view: string }>(data)
}
export async function deleteReport(reportId: string): Promise<void> {
  await api.delete(`/reports/${reportId}`)
}
/** 과제명·rev·설계안·DOE·원본 K파일 링크 수동 설정(부분 갱신). */
export async function patchReportMeta(
  reportId: string,
  body: Partial<{ label: string; project: string; dev_rev: string; variation: string; doe: string; focus: string; kfile_id: number }>,
): Promise<Report> {
  const { data } = await api.patch(`/reports/${reportId}`, body)
  return unwrap<Report>(data)
}
/** 시뮬 조건(scenario.json) 첨부 — 조건 요약 캐시 + K파일 자동매칭. */
export async function attachReportScenario(reportId: string, file: File): Promise<Report> {
  const fd = new FormData()
  fd.append('file', file)
  const { data } = await api.post(`/reports/${reportId}/scenario`, fd)
  return unwrap<Report>(data)
}
// 결과 분석 — 지금까지 MCP 도구로만 열려 있던 것들을 웹에서도 그대로 본다.
export async function reportPartRisk(reportId: string, partId?: number): Promise<ReportPartRisk> {
  const { data } = await api.get(`/reports/${reportId}/parts`, { params: partId != null ? { part_id: partId } : {} })
  return unwrap<ReportPartRisk>(data)
}
export async function reportDirectional(reportId: string, partId?: number): Promise<ReportDirectional> {
  const { data } = await api.get(`/reports/${reportId}/directional`, { params: partId != null ? { part_id: partId } : {} })
  return unwrap<ReportDirectional>(data)
}
export async function reportScatter(
  reportId: string, metric: ScatterMetric = 'peak_stress', partId?: number,
): Promise<ReportScatter> {
  const { data } = await api.get(`/reports/${reportId}/scatter`, {
    params: { metric, ...(partId != null ? { part_id: partId } : {}) },
  })
  return unwrap<ReportScatter>(data)
}
export async function reportEnergy(reportId: string, caseKey?: string): Promise<ReportEnergy> {
  const { data } = await api.get(`/reports/${reportId}/energy`, { params: caseKey ? { case_key: caseKey } : {} })
  return unwrap<ReportEnergy>(data)
}
/** 공간 컨텍스트(부품 위치 시각화) — impact 디바이스 외곽선 + 파트 footprint. */
export async function reportGeometry(reportId: string): Promise<ReportGeometry> {
  const { data } = await api.get(`/reports/${reportId}/geometry`)
  return unwrap<ReportGeometry>(data)
}
/** 한 물리량 기준 (각도/위치 × 값) fact — 마커 시각화용 서버 필터. */
export async function reportQuery(
  reportId: string, opts: { part_id?: number; metric?: string; category?: string; limit?: number } = {},
): Promise<ReportFactQuery> {
  const { data } = await api.get(`/reports/${reportId}/query`, {
    params: { metric: 'peak_stress', limit: 2000, ...opts },
  })
  return unwrap<ReportFactQuery>(data)
}
/** 특정 각도군 표준 통계(분포 + 부품별 위험/민감도) — 선택 모드 인자(미지정=전체 그룹). */
export async function reportAngleStats(
  reportId: string,
  opts: { metric?: string; part_id?: number; category?: string; angle_name?: string; near_lon?: number; near_lat?: number; tol_deg?: number; top_parts?: number } = {},
): Promise<AngleGroupStats> {
  const { data } = await api.get(`/reports/${reportId}/angle-stats`, { params: opts })
  return unwrap<AngleGroupStats>(data)
}
/** 파트별 에너지(IE/KE) 시계열 — deep matsum. part_id 로 한 파트만. */
export async function reportPartEnergy(reportId: string, partId?: number): Promise<PartEnergySeries> {
  const { data } = await api.get(`/reports/${reportId}/part-energy`, { params: partId != null ? { part_id: partId } : {} })
  return unwrap<PartEnergySeries>(data)
}
export async function reportPartSeries(
  reportId: string, caseKey: string, partId: number,
): Promise<ReportPartSeries> {
  const { data } = await api.get(`/reports/${reportId}/cases/${encodeURIComponent(caseKey)}/series`, {
    params: { part_id: partId },
  })
  return unwrap<ReportPartSeries>(data)
}
/** 원본 리포트 HTML 을 blob URL 로 (iframe src 용 — 인증 헤더가 필요해 직접 fetch).
 *  백엔드 download 는 octet-stream 이라 iframe 이 다운로드해버린다 → text/html 로 리타입.
 *
 * ⚠ 이 주소는 **sandbox 를 건 iframe 으로만** 연다(ReportsPanel 의 ReportHtmlFrame — `allow-scripts allow-downloads`,
 * allow-same-origin 없이). blob 주소는 콘솔과 같은 원천이라 sandbox 없이 열면 리포트 안 스크립트가 localStorage 의 로그인 토큰과 부모 창에
 * 닿는다(검토 12-04 — 같은 그룹 공개 리포트로 남의 토큰을 빼 갔다). 실패(없는 파일 · 권한)는 봉투를 풀어 던진다 — 화면이 서버 글을 말한다.
 * 그리고 틀에 붙인 직후 거둔다 — 살아 있는 주소를 새 탭에 열면 sandbox 없이 콘솔 원천에서 돈다(12-12 긴급 고침 · ReportsPanel). */
export async function reportHtmlBlobUrl(sessionId: string, fileId: number): Promise<string> {
  try {
    const res = await api.get(`/sessions/${sessionId}/files/${fileId}/download`, { responseType: 'blob' })
    const html = new Blob([res.data as Blob], { type: 'text/html' })
    return URL.createObjectURL(html)
  } catch (e) {
    await readBlobError(e)
    throw e
  }
}

/** 산출 SVG(단면 그림)를 그림으로 띄울 blob URL. `reportHtmlBlobUrl` 과 같은 선례다.
 *
 * ⚠ 이것은 **`<img src>` 로만** 쓴다. SVG 는 스크립트를 실을 수 있고 파트 제목은 `*PART` 다음
 * 줄의 자유 텍스트라 무엇이든 들어 있다(op 쪽이 이스케이프하지만 방어는 두 겹이어야 한다).
 * `<img>` 로 불러들인 SVG 는 스크립트가 **실행되지 않는다** — `dangerouslySetInnerHTML` 이나
 * `<object>`·`<iframe>` 으로 바꾸면 그 보호가 사라진다. 다운로드 엔드포인트가 MIME 을
 * `application/octet-stream` 으로 주므로 타입은 여기서 정한다. 주소가 아니라 Blob 을 돌려준다 — BlobImg 가 붙을 때 주소를 짓고 그려지면 바로
 * 거둔다(사용자 결정 12-13 Q-a — 살아 있는 같은 원천 blob 주소는 새 탭에서 콘솔 원천의 SVG 문서로 열린다). */
export async function svgBlob(sessionId: string, fileId: number): Promise<Blob> {
  const res = await api.get(`/sessions/${sessionId}/files/${fileId}/download`, { responseType: 'blob' })
  return new Blob([res.data as Blob], { type: 'image/svg+xml' })
}

/** 리포트 임베드 블록 전수 — 무엇이 들어 있나 / 무엇이 아직 해석 안 되나. */
export async function reportBlocks(reportId: string): Promise<ReportBlocks> {
  const { data } = await api.get(`/reports/${reportId}/blocks`)
  return unwrap<ReportBlocks>(data)
}
/** 핫스팟 군집(deep) — 어디가 뜨거운가. */
export async function reportHotspots(
  reportId: string, opts: { criterion?: string; part_id?: number; top?: number; order?: string; case_key?: string } = {},
): Promise<ReportHotspots> {
  const { data } = await api.get(`/reports/${reportId}/hotspots`, { params: opts })
  return unwrap<ReportHotspots>(data)
}
/** 핫스팟 군집을 CAD 피처 잇기 꼴로(view=contract — deck · pid · elem · xyz_mm · frame · quantity · value · unit · time_ms · run · reason).
 *  StepForge 로 넘기는 것은 허브 몫이다 — 화면은 JSON 을 내려받기만 한다(DF-RL8). */
export async function reportHotspotsContract(
  reportId: string, opts: { criterion?: string; case_key?: string; top?: number } = {},
): Promise<Record<string, unknown>> {
  const { data } = await api.get(`/reports/${reportId}/hotspots`, { params: { ...opts, view: 'contract' } })
  return unwrap<Record<string, unknown>>(data)
}
/** 파트쌍 × 각도(위치) 접촉 스칼라(sphere · impact) — 히트맵은 matrix, 한 각도의 엣지는 case_key. */
export async function reportContactProfile(
  reportId: string,
  opts: { metric?: ContactMetric; top?: number; case_key?: string; matrix?: boolean; axis_top?: number } = {},
): Promise<ReportContactProfile> {
  const { data } = await api.get(`/reports/${reportId}/contact_profile`, { params: opts })
  return unwrap<ReportContactProfile>(data)
}
/** 거동 아키타입 군집(impact). */
export async function reportBehaviorClusters(reportId: string): Promise<ReportBehaviorClusters> {
  const { data } = await api.get(`/reports/${reportId}/clusters`)
  return unwrap<ReportBehaviorClusters>(data)
}
/** 큰 분석 블록 요약 — 생성기 summary 를 그대로 싣는다. */
export async function reportAnalytics(reportId: string, block?: string): Promise<ReportAnalytics> {
  const { data } = await api.get(`/reports/${reportId}/analytics`, { params: block ? { block } : {} })
  return unwrap<ReportAnalytics>(data)
}
/** 결과 이미지·영상 목록. 내용은 `mediaBlobUrl` 로 받는다. */
export async function reportMedia(
  reportId: string, opts: { case_key?: string; kind?: string; role?: string; images_only?: boolean } = {},
): Promise<ReportMedia> {
  const { data } = await api.get(`/reports/${reportId}/media`, { params: opts })
  return unwrap<ReportMedia>(data)
}

/** 결과 이미지를 `<img src>` 로 띄울 blob URL.
 *
 * ⚠ `svgBlob` 과 같은 선례이고 같은 이유로 **`<img>` 로만** 쓴다. 다운로드 엔드포인트가
 * MIME 을 `application/octet-stream` 으로 주므로 타입을 여기서 정한다. 확장자로 정하되
 * 모르는 것은 png 로 두지 않고 그대로 octet-stream 을 쓴다 — 틀린 타입을 억지로 붙이면
 * 브라우저가 깨진 그림을 조용히 보여 준다. */
export function mediaMime(path: string): string {
  const ext = path.toLowerCase().slice(path.lastIndexOf('.'))
  const m: Record<string, string> = {
    '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
    '.gif': 'image/gif', '.webp': 'image/webp',
    '.mp4': 'video/mp4', '.webm': 'video/webm',
  }
  return m[ext] ?? 'application/octet-stream'
}
export async function mediaBlobUrl(sessionId: string, fileId: number, path: string): Promise<string> {
  const res = await api.get(`/sessions/${sessionId}/files/${fileId}/download`, { responseType: 'blob' })
  return URL.createObjectURL(new Blob([res.data as Blob], { type: mediaMime(path) }))
}

// ── 3D 뷰어 — 표면 요지 · 표면 바이너리(KRSM) · 부품 찾기 · 두 덱 단면 그림 ──
export async function getSurfaceMesh(sessionId: string, fileId: number, opts: { mode?: 'auto' | 'parts' | 'outer'; pids?: number[] } = {}): Promise<SurfaceMesh> {
  const params: Record<string, string> = { mode: opts.mode ?? 'auto' }
  if (opts.pids?.length) params.pids = opts.pids.join(',')
  const { data } = await api.get(`/sessions/${sessionId}/files/${fileId}/surface-mesh`, { params })
  return unwrap<SurfaceMesh>(data)
}
export async function getSurfaceMeshBin(binUrl: string): Promise<ArrayBuffer> {
  const res = await api.get(binUrl, { responseType: 'arraybuffer' })
  return res.data as ArrayBuffer
}
export async function searchParts(sessionId: string, fileId: number, q: string): Promise<PartSearch> {
  const { data } = await api.get(`/sessions/${sessionId}/files/${fileId}/parts/search`, { params: { q } })
  return unwrap<PartSearch>(data)
}
export async function sectionCompare(body: {
  a: DeckRef; b?: DeckRef | null; axis: 'auto' | 'x' | 'y' | 'z'; at?: number | null; mode: 'panels' | 'overlay'; isotropic?: boolean
}): Promise<SectionCompareResult> {
  const { data } = await api.post('/section-compare', body)
  return unwrap<SectionCompareResult>(data)
}
// 덱 비교 — a 를 비우면 서버가 b 세션의 계보에서 원본을, file_id 를 비우면 주 덱을 찾는다
export type DeckPick = { session_id: string; file_id?: number }
export async function deckCompare(body: { a?: DeckPick; b: DeckPick; limit?: number }): Promise<DeckCompareResult> {
  const { data } = await api.post('/deck-compare', body)
  return unwrap<DeckCompareResult>(data)
}


// 억지끼움 — 검사는 읽기, 설정 만들기는 세션에 YAML 과 합친 곡선을 남긴다. 파일은 번호나 이름
export async function pressfitCheck(sessionId: string, body: { files: number[]; extra?: object }): Promise<PressfitCheckResult> {
  const { data } = await api.post(`/sessions/${sessionId}/pressfit/check`, body)
  return unwrap<PressfitCheckResult>(data)
}
export type PressfitPartRow = { path: string; pids: number[]; files?: number[]; extra?: object; method?: 'stress' | 'refgeom'; flipped?: boolean }
export async function pressmapConfig(sessionId: string, body: { setinstall: number; model: number; parts: PressfitPartRow[]; drawn?: 'free' | 'installed' }): Promise<PressmapConfigResult> {
  const { data } = await api.post(`/sessions/${sessionId}/pressfit/config`, body)
  return unwrap<PressmapConfigResult>(data)
}
