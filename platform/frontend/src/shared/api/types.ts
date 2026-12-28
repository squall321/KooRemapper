// API envelope + domain types (mirror backend schemas).

export interface Envelope<T> {
  success: boolean
  data: T
  message: string | null
  errors: unknown
}

/** 쪽 넘김 목록 — total 은 자르기 전 전체 수, truncated 는 이 쪽 뒤에 더 있다(GET /sessions · /sessions/{id}/jobs). */
export interface Page<T> {
  items: T[]
  total: number
  truncated: boolean
  limit: number
  offset: number
}

export interface User {
  id: number
  email: string
  display_name: string | null
  is_system_admin: boolean
  // 같은 그룹 공유의 그룹 — 포털이 서명한 소속 또는 관리자가 넣은 값(비면 아무와도 같은 그룹이 아니다)
  department?: string | null
  created_at: string
}

export interface TokenInfo {
  id: number
  name: string
  token_prefix: string
  created_at: string
  expires_at: string | null
  last_used_at: string | null
  revoked_at: string | null
  status: 'active' | 'expired' | 'revoked'
}

export interface TokenCreated {
  token: string
  info: TokenInfo
  mcp_add: string
}

export interface SessionSummary {
  id: string
  name: string
  description: string | null
  status: string
  created_at: string
  updated_at: string
  file_count: number | null
  // 허브 과제(과제명) · 개발 단계 — 자동 파이프라인이 이 세션의 과제 · 차수로 읽는다(KR-AP1 · 비면 null)
  task_key?: string | null
  dev_rev?: string | null
  // 같은 그룹 공유 — 공개 범위 · 부른 사람이 주인인가(false 면 읽기 · 내려받기 · 가져오기만) · 주인
  visibility?: SessionVisibility
  mine?: boolean
  owner?: { email: string; display_name: string | null } | null
  // 계보 — 이월 계획으로 지은 파생 세션이면 앞 세션 · 계획 열쇠 · 새 판 과제 · 때 · 지은 신원 · 상태(final · draft), 아니면 null(DF-RL1)
  derived_from?: DerivedFrom | null
  // 주 덱(다른 덱이 부르지 않는 입력 덱이 딱 하나일 때만, 아니면 null)
  main_deck?: MainDeck | null
  // 덱의 요지와 작업 · 리포트 수 — 목록을 brief 로 물었을 때만 있다
  brief?: DeckBrief | null
  activity?: SessionActivity | null
}

// guessed — 주 덱을 정하지 못해 후보 가운데 요소가 가장 많은 덱을 골랐다. mass_g · size_mm 은 제품의 것(바닥판 따위 bulk 개를 뺐다). dt_s 는 시간 간격 어림(초)
export interface DeckBrief {
  file_id: number; filename: string; guessed: boolean
  parts: number | null; mass_g: number | null; bulk: number; size_mm: number[] | null; dt_s: number | null; contacts: number | null
  ready: number; ready_total: number; errors: number; warnings: number; top: string | null
}
export interface SessionActivity {
  jobs: number; running: number; reports: number
  last_job: { id: string; operation: string; status: string; created_at: string } | null
}

// 지금 볼 것(GET /attention) — 급한 차례. kind — job_failed · deck_error · attachment_review · deck_returned · report_critical. href 는 콘솔 안의 주소다
export interface AttentionItem {
  level: 'error' | 'warn' | 'info'; kind: string; title: string; detail: string; href: string
  session_id: string; session_name: string; at: string; ref: string | null
}
export interface Attention {
  items: AttentionItem[]; total: number; capped: boolean; sessions: { mine: number; looked: number }
  running: { id: string; operation: string; status: string; progress: number | null; session_id: string; session_name: string; at: string }[]
}

// 덱 하나의 요지(GET …/files/{id}/overview) — 올릴 때 잰 값만 읽는다. 단위를 알 수 없으면 g · mm · 초 칸이 null 이고 덱 단위의 값만 있다
export interface DeckFinding { level: 'error' | 'warn' | 'info'; code: string; title: string; detail: string; pids: number[]; op: string | null }
export interface DeckStep { pid: number; title: string; dt: number; seconds: number | null; length: number; element: number | null; speed: number; material: string | null }
export interface DeckOverview {
  session_id: string; file_id: number; filename: string
  measured: boolean; why: string | null; headline: string
  purpose: string | null         // 무엇을 푸는 덱인지 한 문장(모르면 null)
  unit: { density: string | null; system: string | null; mixed: boolean } | null
  facts: {
    parts: number; elements: number | null; nodes: number | null; elements_by_type: Record<string, number>; materials: number
    contacts: number | null; ties: number | null; mass: number | null; mass_g: number | null; mass_unknown: number
    // size · core_mass — bulk(남은 파트를 다 합친 것의 3배가 넘게 무겁고 제품의 상자 밖에 있는 강체이거나 제품보다 훨씬 넓은 바닥판 따위)를 뺀 제품의 크기와 질량
    size: number[] | null; size_mm: number[] | null; core_mass: number | null; core_mass_g: number | null
    bulk: { pid: number; title: string; mass: number; grams: number | null }[]
  } | null
  mass_parts: { pid: number; title: string; mass: number; grams: number | null; share: number }[]      // bulk 를 뺀 것 · share 도 제품에서의 몫
  materials: { material: string | null; parts: number; share: number | null }[]
  time_step: {
    dt: number; seconds: number | null; natural: number; scaled: boolean; governing: DeckStep; gain: number | null; parts: DeckStep[]
    // 가벼운데(질량의 합이 제품의 1% 아래) 시간 간격을 붙잡는 파트들 · after 는 그 묶음 다음의 셋
    light: { count: number; pids: number[]; share: number; gain: number; dt: number; seconds: number | null } | null; after: DeckStep[]
    cycles: number | null; per_ms: number | null; rigid: number[]; unknown: number[]; poisson_assumed: number; basis: 'element' | 'edge'
  } | null
  run: {
    end: number | null; end_s: number | null; frames: number | null; plot: number | null; plot_s: number | null; mass_scaling: boolean; unread: string[]
    implicit: boolean            // 암시 해석 — 요소 크기가 시간 간격을 정하지 않아 time_step 이 null 이다
    velocity: { vector: number[]; speed: number; m_s: number | null; drop_height_m: number | null; direction: string; local: boolean } | null
  } | null
  ready: { key: string; state: 'ok' | 'missing' | 'unknown'; text: string; op: string | null }[]
  findings: DeckFinding[]
}

export interface MainDeck { file_id: number; filename: string; parts: number | null; elements: number | null }

export interface DerivedFrom {
  session_id: string
  // 이월 계획의 칸 셋 — 이월로 지은 파생에만 있다
  plan_key?: string
  step_forge_project?: string | null
  state?: 'final' | 'draft'
  at: string
  // 이월로 지었나 · 일괄 후보를 올렸나 · 부품 앱이 돌려준 덱인가 — 이 칸이 생기기 전(12-23) 세션에는 없다
  kind?: 'carryover' | 'variant' | 'app' | 'setdeck'
  // 부품 앱이 적은 출처(kind app 에만). url 은 http(s) 나 `/` 로 시작하는 주소만 서버가 받는다. files · notes 는 세션 상세에만 있다
  app?: string
  app_version?: string
  item?: string
  revision?: string
  url?: string
  actor?: 'person' | 'ai' | 'script'
  files?: { filename: string; sha256: string }[]
  notes?: string[]
  // 인클루드 덱이면 시스템이 건 펼침 잡 — 그 잡만 파생의 걸음이다(사용자 strip 은 닿지 않는다)
  flatten_job_id?: string
}

// 두 덱의 차이와 점검 줄(POST /deck-compare) — 두 값은 늘 [기준, 대상] 차례, 값은 덱 단위 그대로
export interface DeckSide { session_id: string; session_name: string; file_id: number; filename: string }
export interface DeckPart { pid: number; title: string; type: string | null; elements: number | null; thickness: number | null; mass: number | null; mass_g?: number | null; material: string | null }
export interface DeckContact { id: number | null; type: string; title: string; slave: number[]; slave_total: number; master: number[]; master_total: number }
export interface DeckContactMove { removed: number[]; removed_total: number; added: number[]; added_total: number }
type Cut<R> = { total: number; items: R[] }
export interface DeckCompareResult {
  a: DeckSide
  b: DeckSide
  verdict: 'ok' | 'check' | 'broken'
  summary: string
  totals: {
    nodes: (number | null)[]; elements: (number | null)[]; parts: number[]; contacts: number[] | null
    mass: number[]; mass_g?: number[] | null; mass_unknown: number[]; size: (number[] | null)[]; size_mm?: (number[] | null)[] | null
  } | null
  replaced: { mass: number[]; mass_g?: number[] | null; mass_unknown: number[][]; box: unknown; center_shift: number | null; kept?: number[] } | null
  parts: { same: number; removed: Cut<DeckPart>; added: Cut<DeckPart>; changed: Cut<{ pid: number; pid_a?: number; title: string; changes: Record<string, unknown[]> }> } | null
  contacts: { same: number; removed: Cut<DeckContact>; added: Cut<DeckContact>
              changed: Cut<{ id: number | null; type: string; title: string; follows: boolean | null; slave?: DeckContactMove; master?: DeckContactMove; friction?: number[]; shloff?: number[]; area?: number[]; renamed?: string[] }> } | null
  checks: { level: 'error' | 'warn' | 'info'; code: string; message: string; pids?: number[] }[]
  // 세트에서 상세를 켠 덱일 때 — 자리마다 두 덱이 고른 상세(켜지 않았으면 null)
  set?: { slots: { slot: string | null; replaced: string[]; a: SetSlotPick | null; b: SetSlotPick | null; same: boolean }[]; same_base: boolean | null } | null
}

// 세트 상세 — 자리마다 부품 앱의 상세를 켠 덱(백엔드 sessions/setdeck, 기록은 setdeck/1)
export interface SetSlotPick { app: string; item: string; version: number; level: string; groups: string[]; mass_delta_g: number | null }
export interface SetDeckSlot extends SetSlotPick {
  slot: string | null; rel: string | null       // 부품 앱이 파일로 받은 형상을 넣은 덱이면 둘 다 null
  pids_out: { pid: number; name: string | null }[]; pids_in: { pid: number; name: string | null; body: string | null }[]
  contacts: { id: number | null; title: string | null; keyword: string }[]; sets: { id: number | null; title: string | null; keyword: string }[]
}
export interface SetDeckRecord {
  made_by: { app: string }
  config: { id: string | null; project: string | null; revision: string | null; name: string | null } | null
  slots: SetDeckSlot[]; cad_only: { slot: string; groups: string[]; why: string }[]; refit: string[]; later: { tool: string }[]
}
export interface SetDeckLook {
  session_id: string; base_session_id: string | null; job: { id: string; state: DeriveJobState; detail: string | null } | null
  deck: { file_id: number; filename: string } | null; state: 'none' | 'building' | 'failed' | 'off' | 'on' | 'mismatch'; record: SetDeckRecord | null; record_file_id: number | null
}
export interface SetDeckBuilt { session_id: string; state: 'final' | 'draft' | 'off'; created: boolean; unused_bundles: string[] }
export interface SetDeckNeed { slot: string | null; what: 'deck' | 'deck_units' | 'pids' | 'level' | 'alone'; why: string; options: (string | { file_id: number; filename: string })[] | null; suggest?: string | null; pids?: number[] }
export interface SetDeckChoices { slots: Record<string, { pids?: number[]; level?: string; alone?: boolean }>; deck_file_id?: number; deck_units?: string }

export type FoldedWords = Record<string, { count: number; pids: number[] }>
export type DeriveJobState = 'queued' | 'running' | 'done' | 'failed'

// 계보 읽기(GET /sessions/{id}/lineage) — 보기 셋(summary · refusals · children)
export interface SessionLineage {
  session_id: string
  derived_from: DerivedFrom | null
  view: 'summary' | 'refusals' | 'children'
  // 앞 세션 줄 — summary 응답이 1,500 자를 넘으면 세션 id 글만(가까운 것만 남긴다)
  ancestors: ({ session_id: string; plan_key: string | null; state: string | null } | string)[]
  children_total: number
  head_session_id: string | null
  job: { id: string; state: DeriveJobState; detail: string | null } | null
  summary?: {
    plan_key: string
    ok?: boolean
    output_written?: boolean
    deck?: { sha256_in: string | null; sha256_out: string | null }
    counts: Record<string, number>
    // 덱에 넣지 않은 새 파트 수 — 새 파트가 있을 때만
    left_out?: number
    results?: Record<string, number>
    refusals?: FoldedWords
    warnings?: FoldedWords
    quality?: { inverted: number; flipped: number }
    shift?: unknown
    touches_changed?: number
    // 새 파트의 접촉(조각이 든 새 파트가 있을 때만) — 물려받은 수 · 사람이 볼 접촉과 연결 수
    contacts?: { inherited: number; review: number }
    report?: null
    truncated: boolean
    next_cursor: string | null
  } | null
  refusals?: { items: { pid: number | null; kind: string; text: string }[]; total: number; next_cursor: string | null }
  children?: {
    items: { session_id: string; name: string; plan_key: string | null; state: string | null; step_forge_project: string | null;
             at: string | null; job_state: DeriveJobState | null; head: boolean
             kind?: string; app?: string | null; item?: string | null; revision?: string | null }[]
    total: number
    next_cursor: string | null
  }
}

export interface DeriveResult {
  session_id: string
  job_id: string | null
  state: 'final' | 'draft'
  plan_key: string
  created: boolean
  job_state: DeriveJobState | null
}

export type SessionVisibility = 'company' | 'department' | 'team' | 'private'

export interface ModelPart {
  pid: number
  title: string
  elem_class: string
  n_elems: number
  // true 면 2차(고차) 솔리드 파트다(ELFORM 16·17·23~29). 2026-10-17 부터 리더가 절점 칸을 다 읽고 코너를 제자리에
  //   놓으므로 기하 값(area_ext·volume·proj)은 **코너로 잰 값**이다 — `geometry_basis: 'corners'`(휜 모서리는 곧게 본다).
  //   기하를 믿을 수 없는 파트(코너 차례를 모르는 ELFORM 25~28 · 칸이 모자란 카드)만 값이 **null** 이고 까닭은
  //   `geometry_reason`. (2026-10-16 까지는 리더가 앞 8칸만 담아 2차 파트 전부가 null 이었다 — 실측 부피 -48.4%.)
  //   플래그를 파트에도 두는 이유는, 파트 하나만 읽는 소비자가 모델 수준 목록을 못 보기 때문이다.
  second_order?: boolean
  geometry_basis?: 'nodes' | 'corners' | null
  geometry_reason?: string | null
  area_ext: number | null
  volume: number | null
  proj: { x: number; y: number; z: number } | null
  material: {
    mid: number
    kfile?: { keyword?: string; name?: string; E?: number; nu?: number; rho?: number }
    db?: { name: string; category: string; match_basis: string; E_GPa: number } | null
  }
}

export interface ModelEdge {
  a: number
  b: number
  a_title: string
  b_title: string
  /** `*CONTACT_…_ID` 의 CID(없으면 null) — 결과 쪽 접촉 id 와 잇는 열쇠. */
  cid?: number | null
  title?: string
  type?: string
  fs?: number
  gap_min?: number
}

export interface ModelConnectivity {
  contact_edges: ModelEdge[]
  single_surface: { contact: number; type: string; title: string; pids: number[] }[]
  geometric_edges?: ModelEdge[]
  contacts_total: number
  unresolved_sides: number
  /** 못 푼 접촉 면마다 까닭(`_GENERAL`·`_ADVANCED`·순환·없는 세트…) — 그 면의 파트쌍은 연결도에 없다. */
  unresolved_detail?: { contact: number; cid?: number | null; type: string; title: string; side: string; sid: number; styp: number; why: string }[]
}

export interface ModelMeta {
  parts: ModelPart[]
  connectivity: ModelConnectivity
  conventions?: Record<string, string>
  // ⚠ bbox 는 **두 기준**이다. `bbox_all_*` 는 `*NODE` 전체(고아 포함),
  //   `bbox_used_*` 와 `parts[].bbox_*` 는 요소가 쓰는 절점이다.
  //   낙하판·접촉면은 **used** 기준으로 놓아야 한다 — 현장에서 두 값이 14.55mm vs 67.50mm 로
  //   갈려 낙하판이 기기 밖 53mm 에 생겼다. 선언이 없으면 이 신호가 조용히 사라진다.
  // 2차 솔리드 파트가 있으면 센 고아는 상한일 뿐이라 0 이 아닐 때 null 로 온다 — 까닭은 `orphan_nodes_reason`.
  orphan_nodes?: number | null
  orphan_nodes_reason?: string | null
  // 리더가 같은 번호의 뒤 카드에 덮여 잃은 요소 수 · 요소가 다 빠져 parts 에 없는 파트 수(DF-14). 옛 바이너리면 없다
  element_id_collisions?: number | null
  parts_missing?: number | null
  bbox_basis?: string
  bbox_all_min?: number[]
  bbox_all_max?: number[]
  bbox_used_min?: number[]
  bbox_used_max?: number[]
  // ★2차 솔리드(ELFORM 16·17·23~29)를 쓰는 파트 전부. `geometry_basis` 가 'corners' 면 기하 값을 코너로 쟀고,
  //   null 이면 그 파트의 volume·area_ext·proj·edge_len 이 null 이다(코너 차례를 모르는 ELFORM 25~28 · 칸이 모자란 카드).
  //   파트별로는 `ModelPart.second_order`·`geometry_basis`.
  second_order_solid_pids?: { pid: number; elform: number; geometry_basis?: 'corners' | null }[]
  detect?: boolean
  error?: string
}

export interface FileMeta {
  nodes?: number
  elements?: number
  parts?: number
  bbox_min?: number[]
  bbox_max?: number[]
  size?: number[]
  valid?: boolean
  includes?: string[]
  part_titles?: string[]
  keyword_counts?: Record<string, number>
  info_error?: string
  modelmeta?: ModelMeta
  [k: string]: unknown
}

export interface SessionFile {
  id: number
  session_id: string
  filename: string
  kind: 'input' | 'output' | 'generated' | 'report' | 'media' | 'scenario' | 'carryover' | 'variant'
  origin_job_id: string | null
  size_bytes: number
  sha256: string | null
  meta: FileMeta | null
  created_at: string
}

export interface SessionDetail extends SessionSummary {
  files: SessionFile[]
}

export type JobStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'canceled'

export interface Job {
  id: string
  session_id: string
  operation: string
  args: Record<string, unknown>
  resolved_cmd: { argv?: string[]; written_files?: string[]; error?: string } | null
  status: JobStatus
  progress: number | null
  exit_code: number | null
  input_file_ids: number[] | null
  output_file_ids: number[] | null
  error_summary: string | null
  // 성공한 잡에도 남는 경고(개행 왕복 등) — rc=0 인데 산출 덱이 상한 경우가 실제 사고의 모양이었다
  warnings: string[] | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  /** 외부 잡(stcx · 후처리 예약)의 요약 — 아니면 null. 원본 external_ref 는 내보내지 않는다(경로 · id 는 접는다) */
  external?: JobExternal | null
  /** 전체 작업 목록(GET /jobs)에만 — 잡이 든 세션의 이름 */
  session_name?: string | null
}

export interface JobExternal {
  kind: string
  /** 클러스터 쪽 상태(SmartTwinMCP 의 잡 상태 글) */
  cluster_state: string | null
  /** 후처리 꾸러미(해석 온톨로지)를 실었나 */
  ontology: { state: string | null; why?: string } | null
  /** 7-1 매니페스트가 실어 온 이미지 출처(있을 때만) */
  images?: Record<string, unknown>
}

export interface OperationSummary {
  name: string
  category: string
  summary: string
  invocation: 'positional' | 'yaml' | 'external'
  takes_kfile: boolean
  requires_gmsh: boolean
  requires_tetgen: boolean
}

export interface OperationParam {
  name: string
  type: string
  role: string
  required: boolean
  description: string
  order?: number | null
  flag?: string | null
  yaml_path?: string | null
  enum?: string[] | null
  default?: unknown
  /** 고를 값(서버 스키마에는 들지 않는다 — 편집기는 고르기 목록 · 밖이면 경고) */
  choices?: string[] | null
  /** 값이 맞아야 할 정규식(서버 스키마의 pattern) */
  pattern?: string | null
  /** 화면에서 칸을 묶을 이름 */
  group?: string | null
}

// 폼 한 칸의 스키마. `x-group` 은 화면이 칸을 묶을 이름이다(칸이 수십 개인 작업용).
export interface PropDef {
  type: string
  description?: string
  enum?: unknown[]
  default?: unknown
  'x-kind'?: string
  'x-group'?: string
}

export interface JsonSchema {
  type: string
  properties: Record<string, PropDef>
  required: string[]
  additionalProperties: boolean
}

export interface OperationKey {
  path: string
  type: string
  required: boolean
  default?: unknown
  values?: string[] | null
  desc: string
}

export interface OperationPreset {
  name: string
  summary: string
}

export interface OperationDetail extends OperationSummary {
  description: string
  config_style: 'structured' | 'freeform' | null
  params: OperationParam[]
  example: { args: Record<string, unknown>; note: string }
  example_folder: string
  notes: string
  args_schema: JsonSchema
  // deep option reference (source-grounded enrichment); optional for back-compat
  keys?: OperationKey[]
  presets?: OperationPreset[] | null
}

// 낙하/충격 리포트 (deep/sphere/impact)
export type ReportKind = 'deep' | 'sphere' | 'impact'
export interface ReportFinding {
  severity: string
  title: string
  detail: string
  recommendation: string
}
/** 리포트의 결론(GET /reports/{id}/headline) — 서버가 케이스마다의 파트 최댓값에서 센 문장과 표 */
export interface ReportHeadline {
  report_id: string
  measured: boolean                  // 파트마다의 최댓값이 없는 리포트면 false
  headline: string
  points: { key: 'top' | 'where' | 'crowd' | 'previous'; text: string }[]
  caveats: string[]
  metric: string | null
  unit: string | null
  parts: { part_id: number; name: string; value: number; g: number | null; safety_factor: number | null; case_key: string; where: string | null }[]
  sides: { side: string; deck: string | null; n: number; value: number; where: string; in_top: number }[]      // deck — 그 쪽의 덱 축(위치에는 없다)
  findings: {
    severity: string; title: string; count: number; critical: number; detail: string | null; recommendation: string | null
    parts: { part_id: number | null; name: string; severity: string; text: string; detail: string | null; safety_factor: number | null }[]
  }[]
  previous: { id: string; label: string; n_cases: number } | null
}
/** 리포트를 견준 결론(GET /reports/compare) — 첫 것이 기준이고 값은 기준의 단위다 */
export interface ReportComparison {
  measured: boolean                  // 둘 다에 있는 파트별 최댓값이 없으면 false
  metric: string | null
  unit: string | null
  base: string
  others: {
    id: string; headline: string; points: { key: 'same' | 'middle' | 'parts' | 'worst' | 'where'; text: string }[]; caveats: string[]
    ratio: number | null             // 두 리포트에 다 있는 파트의 최악값이 기준의 몇 배인가(그런 파트가 없거나 기준의 값이 0 이면 null)
    same_places: number              // 같은 방향(위치)으로 짝지은 수
    same_set: boolean                // 두 리포트의 방향이 거의 같은 세트인가
  }[]
  parts: {
    part_id: number; name: string | null
    by: Record<string, { value: number; mid: number | null; case_key: string; where: string | null; safety_factor: number | null }>      // mid — 방향의 가운뎃값(다섯 미만이면 null)
  }[]
}
export interface ReportListItem {
  id: string
  kind: ReportKind
  label: string | null
  project_name: string | null
  n_cases: number
  created_at: string
  drop_height?: number | null
  worst_stress?: number | null
  stress_unit?: string               // worst_stress 의 단위 — 목록 · 찾기 행에만 있다(MPa · GPa · Pa)
  max_severity?: string | null
}
export interface Report extends ReportListItem {
  session_id: string
  focus?: string | null              // 초점 라벨(camera-detail 등)
  source_file_id: number | null
  source_kfile_id?: number | null   // 원본 K파일 (1 K : N 리포트)
  scenario_file_id?: number | null
  scenario?: Record<string, unknown> | null  // 시뮬 조건 요약
  scenario_type?: string | null
  eng_meta?: Record<string, unknown> | null  // 과제/rev 수동 메타
  drop_height?: number | null
  worst_stress?: number | null
  worst_g?: number | null
  max_severity?: string | null
  generator: string | null
  doe_strategy: string | null
  test_dir: string | null
  sim_params: Record<string, unknown> | null
  parts: Array<{ part_id: number; name: string; group: string }> | null
  findings: ReportFinding[] | null
  summary: Record<string, unknown> | null
  cad?: ReportCad | null             // 붙인 CAD 형상 묶음(StepForge fe_cad) — 변형 뷰어가 연다
}
/** 붙인 CAD 묶음의 파트 한 줄 — glb 노드를 FE 파트(pid)에 잇는다(받는 쪽 검사를 통과한 요약). */
export interface ReportCadPart {
  pid: number
  part_key: string | null
  name: string | null
  color: unknown
  material: string | null
  glb: { file: string; node: number; mesh: number }
  rows: number
  nnz: number
  dist_mm_max: number | null
}
/** 리포트에 붙인 StepForge fe_cad 묶음(C-6 가중치 · C-7 glb) — `POST /reports/{id}/cad` 가 채운다. */
export interface ReportCad {
  key: string
  attached_at: string
  deck: { file?: string; sha256?: string } | null
  cad_project: { id?: string; name?: string; facet_body?: boolean } | null
  step_revision: Array<{ file?: string; sha256?: string }> | null
  units: Record<string, string> | null
  render_variant: boolean
  view: {
    glb: Array<{ file: string; file_id: number }>
    weights: { file: string; file_id: number }
    bin: { file: string; file_id: number }
  }
  parts: ReportCadPart[]
  n_parts: number
  rows: number
  nnz: number
  pids_matched: number
  pids_bundle_only: number[]
  /** 묶음에 든 파일(이름 · sha256) — 갈아 끼우면 서버가 이 파일들을 지운다 */
  files?: Array<{ file: string; sha256?: string }>
  warnings: string[]
}
/** 최악값 + 그 값이 나온 케이스 — 분석 응답이 공통으로 쓰는 모양. */
export interface WorstRef {
  value: number | null
  case_key: string | null
  /** 그 케이스가 실제로 떨어진 쪽(부딪힌 자리) — 파트 위험도에만 있다 */
  where?: string | null
  part_id?: number | null
  part_name?: string | null
}
export interface ReportPartRisk {
  report_id: string
  kind: ReportKind
  parts: Array<{
    part_id: number
    part_name: string | null
    worst_stress: WorstRef
    worst_g: WorstRef
    worst_disp: WorstRef
    min_safety_factor: number | null
  }>
}
export interface ReportDirectional {
  report_id: string
  kind: ReportKind
  part_id: number | null
  directions: Array<{
    category: string
    n_cases: number
    worst_stress: WorstRef
    worst_g: WorstRef
  }>
}
export type ScatterMetric = 'peak_stress' | 'peak_g' | 'peak_disp'
export interface ReportScatter {
  kind: ReportKind
  note?: string
  metric?: ScatterMetric
  part_id?: number | null
  n_cases?: number
  n_bases?: number
  /** 방향당 표본이 1개뿐이라 산포가 0인 상태 — 값이 아니라 DOE 설계의 문제다. */
  degenerate?: boolean
  most_severe?: { base?: string; representative?: string | null; worst_value?: number | null } | null
  most_scattered?: { base?: string; representative?: string | null; cov?: number | null } | null
  groups?: Array<{
    base: string
    category: string
    representative: string | null
    n: number
    mean: number | null
    std: number | null
    cov: number | null
    min: number | null
    max: number | null
    worst_value: number | null
    worst_case_key: string | null
  }>
}
/** 하중경로 노드(파트·충격체). 압축본에는 원해상도 피크가 없어 null 이다(`form_note`). */
export interface EnergyFlowNode {
  node_id: string | null
  name?: string | null
  is_impactor: boolean
  peak_ke: number | null
  peak_ie: number | null
  final_ke: number | null
  final_ie: number | null
}
export interface EnergyFlowEdge {
  src: string
  dst: string
  name?: string | null
  contact_id?: number | null
  peak_force: number | null
  total_work: number | null
  total_impulse: number | null
  confidence: number | null
  first_engage_idx?: number | null
  first_engage_t?: number | null
}
export interface EnergyFlow {
  form: 'neutral' | 'html_compact'
  form_note?: string
  impactor_ke_initial: number | null
  impactor_ke_final: number | null
  energy_dissipated: number | null
  propagation_order?: string[] | null
  nodes: EnergyFlowNode[]
  edges: EnergyFlowEdge[]
  contact?: Record<string, unknown>
}
export interface ReportEnergy {
  kind: ReportKind
  note?: string
  energy_balance?: {
    energy_ratio_min: number | null
    energy_ratio_max: number | null
    has_mass_added: boolean | null
    normal_termination: boolean | null
  }
  /** deep: {t:[], <계열명>:[]}. sphere/impact 는 energy_flow 쪽에 담긴다. */
  energy_series?: Record<string, number[]> | null
  energy_flow?: EnergyFlow | null
  /** 실제로 쓴 케이스 — case_key 를 안 주면 대표 하나, 주었는데 상세가 없으면 null(다른 각도로 떨어지지 않는다). */
  flow_case_key?: string | null
  n_flows?: number
  /** 상세(시계열)는 생성기가 상위 각도에만 싣는다 — 그 사유. */
  detail_note?: string
  available_case_keys?: string[]
  /** 상세가 있는 케이스 전체 수 · available_case_keys 뒤에 더 있음(한 쪽 200 개 — offset 으로 넘긴다) */
  available_case_keys_total?: number
  available_case_keys_truncated?: boolean
  contacts?: Array<{ id: number | null; name: string | null; side: number | string | null; peak_fmag: number | null }>
  contact_metrics?: Record<string, unknown> | null
  has_matsum?: boolean
}
/** 시계열 — kind 마다 담기는 키가 다르다(deep=stress/motion, sphere=*_ts). */
export interface ReportPartSeries {
  kind: ReportKind
  case_key?: string
  part_id: number
  note?: string
  stress?: Record<string, { t?: number[]; max?: number[]; avg?: number[]; global_max?: number | null }>
  motion?: Record<string, unknown>
  stress_ts?: number[][] | null
  strain_ts?: number[][] | null
  g_ts?: number[][] | null
  disp_ts?: number[][] | null
}
export interface ReportGeometry {
  kind: ReportKind
  device_outline: number[][] | null
  device_bbox: { xmin: number; xmax: number; ymin: number; ymax: number } | null
  // ⚠ `synthetic_footprint` — 상류 생성기가 **파트 id 해시로 지어낸** 사각형이라는 표시다
  //   (실측 형상이 아니다). 그리는 쪽이 반드시 가려 보여야 한다.
  parts: Array<{ part_id: number; name: string | null; group: string | null; footprint: number[][] | null; synthetic_footprint?: boolean; zmin: number | null; zmax: number | null }>
  synthetic_footprints?: number
  footprints_are_measured?: boolean
  footprint_warning?: string
}
export interface ReportFact {
  case_key: string
  identity: Record<string, unknown> | null
  part_id: number
  part_name: string | null
  quantity: string
  value: number
  at_time?: number
}
export interface ReportFactQuery {
  report_id: string
  kind: ReportKind
  metric: string
  n_matched: number
  returned: number
  truncated: boolean
  facts: ReportFact[]
}
/** 각도군 표준 통계 — 분포(백분위·IQR·CoV) + 부품별 위험·민감도. */
export interface AngleStatBlock {
  n: number; mean: number; std: number; cov: number | null
  min: number; p05: number; p25: number; median: number; p75: number; p95: number; max: number
  iqr: number; range: number
}
export interface AnglePartRow {
  part_id: number; part_name: string | null; n: number; mean: number; worst: number; cov: number | null
}
export interface AngleGroupStats {
  report_id: string
  kind: ReportKind
  metric: string
  part_id: number | null
  available_metrics: string[]
  selection?: { mode: string; category?: string; angle_name?: string; near_lon?: number; near_lat?: number; tol_deg?: number }
  n_cases_total: number
  n_groups?: number
  groups: Array<{
    group_key: string
    category: string
    representative: string | null
    stats: AngleStatBlock
    worst: { value: number; angle_name: string | null; part_id: number; part_name: string | null; case_key: string }
    parts?: { top_risk: AnglePartRow[]; most_sensitive: AnglePartRow[] }
  }>
  note?: string | null
}
/** 파트별 에너지(내부 IE·운동 KE) 시계열 — deep matsum(있을 때). */
export interface PartEnergySeries {
  kind: ReportKind
  t?: number[] | null
  part_id?: number | null
  parts: Array<{
    part_id: number; part_name: string | null
    internal_energy: number[] | null; kinetic_energy: number[] | null
    peak_internal_energy: number | null; peak_kinetic_energy: number | null
    hourglass_energy?: number[]
  }>
  note?: string | null
}

export interface ReportCase {
  id: number
  report_id: string
  case_key: string
  identity: Record<string, unknown> | null
  num_states: number | null
  success: boolean | null
  parts_metrics: Record<string, Record<string, number | null>> | null
  max_stress: number | null
  max_g: number | null
  max_disp: number | null
  min_safety_factor: number | null
}

// ── 리포트 블록·핫스팟·군집·미디어 (2026-10-13) ──────────────────────────────
// ★왜 이 타입들이 있나 — 리포트 임베드 데이터의 블록 상당수가 플랫폼에서 **버려지고** 있었다
//   (실측: deep 21키 중 11, impact 27키 중 18). 그중에 핫스팟 군집 102레코드와 거동 군집이
//   있었다. 선언이 없으면 신호가 조용히 사라지므로 여기에 적어 둔다.

export interface ReportBlock {
  name: string
  type: string
  count: number | null
  sub_keys: string[]
  item_type?: string | null
  bytes: number
  /** 정규화가 해석하는가. false 는 "쓸 수 없다" 가 아니라 "아직 해석 안 한다" 다. */
  read_by_parser: boolean
}
export interface ReportBlocks {
  n_blocks: number
  n_unread: number
  blocks: ReportBlock[]
}

export interface HotspotCluster {
  part_id: number
  part_name?: string | null
  criterion?: string | null
  direction?: string | null
  /** ⚠ true 면 값이 고르다 — 그 군집은 '가장 뜨거운 곳' 이 **아니다**. */
  uniform: boolean
  top_percent?: number | null
  threshold_value?: number | null
  distance_threshold?: number | null
  element_count_selected?: number | null
  element_count_total?: number | null
  rank?: number | null
  center?: number[] | null
  radius_enclosing?: number | null
  radius_rms?: number | null
  element_count?: number | null
  volume?: number | null
  /** ⚠ `min_principal` 기준의 값은 **음수**다 — 크기는 절대값으로 비교해야 한다. */
  stress_max?: number | null
  stress_mean?: number | null
  strain_max?: number | null
  peak_element_id?: number | null
  peak_time?: number | null
  /** sphere — 그 군집이 난 각도 런. */
  case_key?: string | null
  angle?: { name?: string | null; roll?: number | null; pitch?: number | null; yaw?: number | null; category?: string | null } | null
  energy_total?: number | null
  energy_max?: number | null
}
/** sphere — 파트 × 기준마다 **전 각도에서** 가장 센 군집 하나. */
export interface HotspotEnvelope {
  part_id: number | null
  part_name?: string | null
  criterion?: string | null
  n_angles: number
  worst_case_key: string | null
  worst_angle?: HotspotCluster['angle']
  stress_max: number | null
  element_count?: number | null
  radius_enclosing?: number | null
  center?: number[] | null
  peak_time?: number | null
}
export interface ReportHotspots {
  available: boolean
  kind?: ReportKind
  n_records?: number
  n_clusters?: number
  n_clusters_all?: number
  n_angles_total?: number
  n_angles_with_clusters?: number
  envelope?: HotspotEnvelope[]
  envelope_note?: string
  /** 생성기 상한(군집 2만)에 걸려 일부만 실렸다는 말 — 조용히 자른 것이 아니다. */
  cap_note?: string
  /** HTML 압축본에 없는 값(uniform·부피·평균응력) — 지어내지 않는다. */
  compact_note?: string
  mesh_note?: string
  hotspot_parts?: number[] | null
  criteria?: string[]
  parts?: number[]
  order?: string
  order_note?: string
  clusters: HotspotCluster[]
  uniform_records?: number
  uniform_note?: string
  truncated?: { returned: number; total: number }
  note?: string
}

export interface BehaviorClusterGroup {
  archetype: string
  index: number | null
  n_positions: number
  positions: string[]
}
export interface ReportBehaviorClusters {
  available: boolean
  n_clusters?: number | null
  n_archetypes_used?: number
  /** ⚠ true 면 선언한 군집 수와 **실제로 쓰인** 수가 다르다 — "N 가지 거동" 으로 읽으면 안 된다. */
  degenerate?: boolean
  degenerate_note?: string
  /** ⚠ true 면 **합성**이다 — 결론의 근거로 쓰면 안 된다. */
  is_mock?: boolean
  mock_note?: string
  archetypes?: string[]
  features_used?: string[]
  n_positions_labeled?: number
  groups?: BehaviorClusterGroup[]
  note?: string
}

export interface AnalyticsSub {
  name: string
  summary?: unknown
  values?: Record<string, unknown>
  detail_shape?: Record<string, unknown>
  /** "값이 0" 이 아니라 **계산되지 않았다**는 뜻. */
  not_computed?: string[]
  not_computed_note?: string
  shape?: unknown
}
export interface ReportAnalyticsBlock {
  name: string
  available: boolean
  bytes?: number
  n_subs?: number
  subs?: AnalyticsSub[]
  note?: string
}
export interface ReportAnalytics {
  n_blocks: number
  requested?: string | null
  raw_access_note?: string
  blocks: ReportAnalyticsBlock[]
}

export interface ReportMediaItem {
  path: string
  stored_as?: string
  file_id: number
  bytes: number
  kind: 'image' | 'video'
  /** ⚠ 모델이 볼 수 있는지 — png/jpeg/gif/webp 는 보고 **mp4 는 못 본다**. */
  can_llm_view: boolean
  case_key?: string | null
  set_name?: string | null
  role?: string | null
  declared?: boolean
}
export interface ReportMedia {
  report_id: string
  kind: string
  n_total: number
  n_returned: number
  n_images: number
  n_videos: number
  cases_with_media: string[]
  media: ReportMediaItem[]
  note?: string
}

// ── 파트쌍 × 각도(위치) 접촉 프로파일 (sphere · impact) ──────────────────────
export interface ContactProfilePair {
  key: string
  src: string
  dst: string
  src_name?: string | null
  dst_name?: string | null
  contact_id?: number | null
  name?: string | null
  /** false 면 접촉 정의가 파트로 분해되지 않았다(single-surface 등) — 파트쌍이 아니다. */
  resolved: boolean
  n_engaged: number
  peak: number | null
  peak_case_key: string | null
  peak_label: string | null
}
export interface ContactProfileAxis {
  case_key: string | null
  label: string | null
  roll?: number | null
  pitch?: number | null
  yaw?: number | null
  category?: string | null
  x?: number | null
  y?: number | null
  face?: string | null
  n_engaged: number
  top_pair: string | null
  top_value: number | null
}
export interface ContactProfileEdge {
  key: string
  src: string
  dst: string
  src_name?: string | null
  dst_name?: string | null
  name?: string | null
  resolved: boolean
  peak_force: number | null
  total_impulse: number | null
  total_work: number | null
}
export type ContactMetric = 'pf' | 'ti' | 'tw'
export interface ReportContactProfile {
  available: boolean
  kind: ReportKind
  metric: ContactMetric
  metric_name?: string
  note?: string
  error?: string
  trust?: { n_runs?: number; n_available?: number; n_interfaces?: number; newton3_worst_rel?: number | null; n_one_sided?: number }
  axis_kind?: 'angle' | 'position'
  n_pairs?: number
  n_resolved?: number
  n_axis?: number
  pairs?: ContactProfilePair[]
  axis_summary?: ContactProfileAxis[]
  at?: { case_key: string; found: boolean; label?: string | null; edges?: ContactProfileEdge[]; note?: string }
  /** 히트맵용 — None 칸은 '그 각도에 그 접촉이 없다'(0 이 아니다). 크면 null + matrix_note. */
  matrix?: { pairs: string[]; values: (number | null)[][] } | null
  matrix_note?: string
}

// ── 3D 뷰어(같은 그룹 보기 B · C · D) ──
export interface SurfPart {
  pid: number
  title: string
  kind: 'solid' | 'shell' | 'tshell' | 'mixed'
  n_elements: number
  first_triangle: number
  triangle_count: number
  bbox_min: [number, number, number] | null
  bbox_max: [number, number, number] | null
}

export interface SurfaceMesh {
  format: 'KRSM'
  version: number
  model: string
  n_vertices: number
  n_triangles: number
  bin_bytes: number
  bbox_min: [number, number, number]
  bbox_max: [number, number, number]
  parts: SurfPart[]
  faces: { part_boundary: number; interfaces: number; degenerate: number }
  // 그리지 않은 것 — 줄 · 점 요소 수 · 기하를 믿을 수 없는 2차 파트 · 리더가 읽지 않는 요소 카드(키워드 → 수)
  skipped: { line_elements: number; second_order_pids: number[]; second_order_reason: string | null; unread_elements?: Record<string, number> }
  notes: string[]
  mode?: 'part_boundary' | 'outer'
  pids_filter?: number[] | null
  pids_missing?: number[]
  mode_requested: 'auto' | 'parts' | 'outer'
  mode_used: 'parts' | 'outer'
  fallback: string | null
  cache: 'hit' | 'miss'
  bin_url: string
}

export interface PartSearchItem { pid: number; title: string; score: number; how: string; why: string[] }
export interface PartSearch {
  query: string
  n_parts: number
  total: number
  items: PartSearchItem[]
  llm: { state: 'off' | 'skipped' | 'ok' | 'error'; note: string; why: string; cached?: boolean }
}

export interface DeckRef { session_id: string; file_id: number }
export interface SectionCompareResult {
  summary: Record<string, unknown> & { axis?: string; at?: number }
  svg: string
  cache: 'hit' | 'miss'
  a: DeckRef & { filename: string }
  b: (DeckRef & { filename: string }) | null
}


// 억지끼움 — 부품 정보 · 설치 정보 검사와 pressmap 설정(백엔드 pressfit)
export type PressfitNote = { field: string; text: string; who?: string }
export type PressfitAssumption = { field: string; used: string; why: string; effect: string; part_uid?: string | null }
export type PressfitRange = { min: number; p50: number; max: number }
export interface PressfitCheckResult {
  kind: 'flatpart' | 'setinstall'
  ok: boolean
  problems: PressfitNote[]
  warnings: PressfitNote[]
  // 부품
  app?: string | null
  part_uid?: string | null
  press_ready?: boolean
  needs_for_press?: PressfitNote[]
  view?: { name?: string; thickness_basis?: string; layers?: { index: number; name?: string; thickness_mm?: number }[]; already_installed?: { why?: string }; own_prestress?: { file?: string; why?: string } }
  laws?: { layer: number; kind: 'modulus' | 'curve' | 'rigid'; modulus_MPa?: number; points?: number; strain_max?: number; pressure_max_MPa?: number }[]
  assumptions?: PressfitAssumption[]
  // 설치 정보
  parts?: { path: string; name?: string | null; role: 'hard' | 'soft' | 'thin' | 'unknown'; body_uid?: string | null; deck_pids?: number[] | null }[]
  seats?: { region: number; hard_below: string; hard_above: string; order: string[]; height_mm: PressfitRange | null }[]
  unresolved?: { type: string; parts: string[]; question?: string }[]
  uncovered?: string[]
}
export interface PressmapConfigResult {
  ready: boolean
  needs: PressfitNote[]
  warnings: PressfitNote[]
  assumptions: PressfitAssumption[]
  yaml: string | null
  files: { id: number; filename: string; sha256: string }[]
  left_out: { why: string; region?: number; parts?: string }[]
  from_deck?: { path: string; pids: number[] }[]          // 상세를 켠 덱의 기록에서 번호를 찾은 몸체
  preview: { seat: string; height_mm: PressfitRange | null; free_mm?: number; pressure_MPa?: { p50: number | null; max: number | null }; compression?: Record<string, number[]>; note?: string }[]
}
