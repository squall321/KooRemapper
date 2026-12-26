// 캠페인 작업대의 API — 캠페인 만들기 · 목록 · 하나 · 고치기 · 지우기, 런 목록 · 적재 · 건강 · 출처 · 추출 · 삭제 허가, 각도 분석 · 여유 · 지도 · 자리 · 핫스팟, 비교 · 짝 표 · 설정 쌍, 설정 한 번에, 보고서용 묶음(/campaigns · /part-maps · /bundles)
import axios from 'axios'
import { api, readBlobError, unwrap } from '@/shared/api/client'

// ── 공용 꼴 ──────────────────────────────────────────────────────────────────

export interface Impactor { mass_g?: number | null; height_mm?: number | null; ke_mj?: number | null }
export interface ThresholdBundle {
  values: Record<ThresholdKey, number>
  ref: string
  changed: ThresholdKey[]
  defaults: Record<ThresholdKey, number>
}
export type ThresholdKey = 'energy_ratio_max' | 'hg_over_ie_max' | 'added_mass_pct_max' | 'ke0_rel_tol' | 'contact_energy_min_mJ'
export const THRESHOLD_KEYS: ThresholdKey[] = ['energy_ratio_max', 'hg_over_ie_max', 'added_mass_pct_max', 'ke0_rel_tol', 'contact_energy_min_mJ']
/** 문턱 칸 이름 · 뜻(백엔드 campaigns/health.py) — 0 보다 커야 하는 칸(gt0)과 0 이상이면 되는 칸 */
export const THRESHOLD_INFO: Record<ThresholdKey, { label: string; hint: string; min: 'gt0' | 'ge0' | null }> = {
  energy_ratio_max: { label: '에너지비 상한', hint: '넘으면 warn', min: 'gt0' },
  hg_over_ie_max: { label: 'HG/IE 상한(비)', hint: '0.10 이 10 % — 이 값 이상이면 warn', min: 'gt0' },
  added_mass_pct_max: { label: '추가 질량 상한(%)', hint: '기기 값(없으면 전체 값)이 넘으면 warn', min: 'ge0' },
  ke0_rel_tol: { label: '첫 KE 허용 차(비)', hint: '½mv² 와 이만큼 넘게 다르면 warn(KE 튐)', min: 'ge0' },
  contact_energy_min_mJ: { label: '접촉 에너지 하한(mJ)', hint: '이보다 낮으면 warn', min: null },
}

export interface RequiredItem { field: string; parts: number[] | null; states: 'all' | 'sampled' }
export interface Counts { listed: number; pending: number; received: number; skipped: number; rejected: number; with_report: number }

export interface Campaign {
  campaign_id: string
  name: string
  project: string | null
  dev_rev: string | null
  analysis_method: string | null
  analysis_target: string | null
  doe_strategy: string | null
  drop_height_mm: number | null
  duration_ms: number | null
  thickness_axis: 'X' | 'Y' | 'Z' | null
  impactor: Impactor | null
  health_thresholds: ThresholdBundle
  required_extractions: RequiredItem[] | null
  created_at: string
  runs_listed?: number
  runs_reported?: number
  counts?: Counts
  environment?: string
}

/** 설명 칸 — 만들기 · 고치기가 함께 쓴다(이름은 만들 때 필수) */
export interface CampaignFields {
  name?: string
  project?: string | null
  dev_rev?: string | null
  analysis_method?: string | null
  analysis_target?: string | null
  doe_strategy?: string | null
  drop_height_mm?: number | null
  duration_ms?: number | null
  thickness_axis?: 'X' | 'Y' | 'Z' | null
  impactor?: Impactor | null
}

/** 어디서 나온 값인가 — 떨어진 쪽(리포트 화면과 같은 말) · 덱 축 라벨 · 그 런의 리포트 */
export interface Spot { where: string; label: string | null; run_key: string; case_key: string; report_id: string }
/** 기준 하나의 여유 — ratio 1 이상이면 넘은 것, null 이면 재지 못했고 why 가 까닭이다 */
export interface OverviewCheck extends Partial<Spot> {
  target: string; /** 「모든 파트」 의 기준이면 그 말 */ scope: string | null; axis: string; axis_label: string; unit: string; criterion: number; value: number | null; ratio: number | null
  n: number; over: number; part_id: number | string | null; part: string | null; failure_mode: string | null; why: string | null
}
/** 캠페인의 결론(GET /campaigns/{id}/overview) — 문장은 서버가 짓는다 */
export interface CampaignOverview {
  measured: boolean; headline: string; caveats: string[]; metric: 'peak_stress' | 'peak_g' | null; unit: string | null
  points: Array<{ key: 'over' | 'rest' | 'top' | 'where' | 'crowd' | 'left_out'; text: string }>
  parts: Array<Spot & { part_id: number; name: string; value: number }>
  // 결론이 말하는 파트와 지표 — sides · map 의 값이 이것이다(응력이 가장 큰 파트가 아닐 수 있다)
  subject: { part_id: number | string; name: string; what: string; metric: string; unit: string; limit: number | null } | null
  sides: Array<{ side: string; /** 그 쪽의 덱 축 */ deck: string | null; n: number; value: number; where: string; in_top: number }>
  checks: OverviewCheck[]
  map: { part_id: number | string; name: string; what: string; metric: string; unit: string; limit: number | null; points: Array<{ key: string; name: string; lon: number; lat: number; value: number }> } | null
  left_out: Array<{ reason: string; runs: number; text: string; fix: string | null; tab: string | null }>
  counted: { listed: number; with_report: number; included: number }
  next: Array<{ tab: string; view: string | null; text: string }>
}

/** 실패 봉투의 data.campaign_id — 같은 이름이 있으면(409) 그 캠페인 */
export function conflictCampaignId(e: unknown): string | null {
  if (!axios.isAxiosError(e) || e.response?.status !== 409) return null
  const d = (e.response.data as { data?: { campaign_id?: unknown } } | undefined)?.data
  return typeof d?.campaign_id === 'string' ? d.campaign_id : null
}

// ── 캠페인 ───────────────────────────────────────────────────────────────────

export async function listCampaigns(p: { q?: string; project?: string; limit: number; offset: number }): Promise<{ total: number; campaigns: Campaign[] }> {
  const params: Record<string, string | number> = { limit: p.limit, offset: p.offset }
  if (p.q?.trim()) params.q = p.q.trim()
  if (p.project?.trim()) params.project = p.project.trim()
  const { data } = await api.get('/campaigns', { params })
  return unwrap<{ total: number; campaigns: Campaign[] }>(data)
}
export async function createCampaign(body: CampaignFields & { name: string }): Promise<Campaign> {
  const { data } = await api.post('/campaigns', body)
  return unwrap<Campaign>(data)
}
export async function getCampaign(id: string): Promise<Campaign> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}`)
  return unwrap<Campaign>(data)
}
export async function campaignOverview(id: string): Promise<CampaignOverview> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/overview`)
  return unwrap<CampaignOverview>(data)
}
export async function updateCampaign(id: string, body: CampaignFields): Promise<Campaign & { changed: string[] }> {
  const { data } = await api.patch(`/campaigns/${encodeURIComponent(id)}`, body)
  return unwrap<Campaign & { changed: string[] }>(data)
}
export interface DeleteResult {
  campaign_id: string; name: string
  removed: { runs: number; part_groups: number; criteria: number; sites: number }
  kept: { reports: number; bundles: number }
}
export async function deleteCampaign(id: string): Promise<DeleteResult> {
  const { data } = await api.delete(`/campaigns/${encodeURIComponent(id)}`)
  return unwrap<DeleteResult>(data)
}

// ── 런 목록 · 적재 ───────────────────────────────────────────────────────────

export type RunState = 'pending' | 'received' | 'skipped' | 'rejected'
export const RUN_STATES: RunState[] = ['pending', 'received', 'skipped', 'rejected']
export interface IngestRun {
  run_key: string; doe: string | null; pitch: number | null; roll: number | null; ingest_state: RunState
  report_id: string | null; content_sha256: string | null; reject_reason: string | null; ingested_at: string | null
}
export interface IngestStatus { counts: Counts; matched: number; runs: IngestRun[]; limit: number; offset: number }
export async function ingestStatus(id: string, p: { state?: string; limit: number; offset: number }): Promise<IngestStatus> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/ingest-status`, { params: { ...p, state: p.state || undefined } })
  return unwrap<IngestStatus>(data)
}
export interface ManifestResult { campaign_id: string; added: number; updated: number; unchanged: number; listed: number }
export async function uploadManifest(id: string, runs: Record<string, unknown>[]): Promise<ManifestResult> {
  const { data } = await api.post(`/campaigns/${encodeURIComponent(id)}/runs`, { runs })
  return unwrap<ManifestResult>(data)
}

// ── 건강 · 출처 · 추출 · 삭제 허가 ───────────────────────────────────────────

export interface Validity { status: 'valid' | 'warn' | 'invalid'; reasons: string[] }
export interface HealthRun {
  run_key: string; doe: string | null; pitch: number | null; roll: number | null; report_id: string | null
  config_generation: string | null; superseded_by: string | null; validity: Validity
  health: Record<string, unknown> | null; excluded_by: string[]
}
export interface HealthHeader { total: number; included: number; excluded: number; excluded_by: Record<string, number>; valid: number; warn: number; invalid: number; line: string }
export interface HealthTable { header: HealthHeader; thresholds: ThresholdBundle; include_invalid: boolean; matched: number; runs: HealthRun[] }
export async function healthTable(id: string, p: { include_invalid: boolean; limit: number; offset: number }): Promise<HealthTable> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/health`, { params: p })
  return unwrap<HealthTable>(data)
}
export async function setThresholds(id: string, body: Partial<Record<ThresholdKey, number | null>>): Promise<{ thresholds: ThresholdBundle }> {
  const { data } = await api.put(`/campaigns/${encodeURIComponent(id)}/health-thresholds`, body)
  return unwrap<{ thresholds: ThresholdBundle }>(data)
}
export interface Provenance {
  generations: Array<{ config_generation: string | null; runs: number }>
  mixed_config: boolean
  counts: { listed: number; with_provenance: number; provenance_missing: number; superseded: number }
  matched: number
  runs: Array<{ run_key: string; doe: string | null; report_id: string | null; config_generation: string | null; superseded_by: string | null; provenance: Record<string, unknown> | null }>
}
export async function provenance(id: string, p: { config_generation?: string; limit: number; offset: number }): Promise<Provenance> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/provenance`, { params: { ...p, config_generation: p.config_generation || undefined } })
  return unwrap<Provenance>(data)
}
export async function setRequired(id: string, items: RequiredItem[]): Promise<{ required_extractions: RequiredItem[] | null }> {
  const { data } = await api.put(`/campaigns/${encodeURIComponent(id)}/required-extractions`, { required_extractions: items })
  return unwrap<{ required_extractions: RequiredItem[] | null }>(data)
}
export interface Clearance { status: 'allow' | 'hold' | 'deleted'; reasons: string[]; missing: Array<Record<string, unknown>> }
export interface PeakProvenance { known: boolean; peak_source: string | null; states_read: number | null; states_total: number | null; peak_may_be_missed: boolean | null }
export interface ClearanceTable {
  header: { total: number; allow: number; hold: number; deleted: number; reasons: Record<string, number>; line: string }
  required_extractions: RequiredItem[] | null
  matched: number
  runs: Array<{ run_key: string; doe: string | null; report_id: string | null; extraction: Record<string, unknown> | null; peak_provenance: PeakProvenance; clearance: Clearance }>
}
export async function deletionClearance(id: string, p: { status?: string; limit: number; offset: number }): Promise<ClearanceTable> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/deletion-clearance`, { params: { ...p, status: p.status || undefined } })
  return unwrap<ClearanceTable>(data)
}

/** 리포트 하나(런 하나)의 건강 · 추출(GET /reports/{id}/health · /extraction) — 캠페인 주인이 아니면 campaign · run_key 가 비어 온다 */
export interface ReportHealth {
  report_id: string; campaign: { campaign_id: string; name: string; run_key: string } | null; run_key: string | null
  validity: Validity; health: Record<string, unknown> | null; excluded_by: string[]; config_generation?: string | null
  superseded_by?: string | null; thresholds: ThresholdBundle | null
}
export interface ReportExtraction {
  report_id: string; campaign: { campaign_id: string; name: string; run_key: string } | null; run_key: string | null
  extraction: Record<string, unknown> | null; peak_provenance: PeakProvenance; clearance: Clearance | null
}
export async function reportHealth(reportId: string): Promise<ReportHealth> {
  const { data } = await api.get(`/reports/${encodeURIComponent(reportId)}/health`)
  return unwrap<ReportHealth>(data)
}
export async function reportExtraction(reportId: string): Promise<ReportExtraction> {
  const { data } = await api.get(`/reports/${encodeURIComponent(reportId)}/extraction`)
  return unwrap<ReportExtraction>(data)
}

// ── 각도 분석 ────────────────────────────────────────────────────────────────

/** 각도 지표(백엔드 angles.METRICS) — 이름 · 단위. MET-* 별칭도 서버가 받지만 화면은 이름으로 고른다 */
export const METRICS: Array<{ key: string; label: string }> = [
  { key: 'peak_stress', label: '최대 응력(MPa)' }, { key: 'peak_strain', label: '최대 변형률' }, { key: 'peak_g', label: '최대 G' },
  { key: 'peak_disp', label: '최대 변위(mm)' }, { key: 'peak_principal', label: '최대 주응력(MPa)' }, { key: 'min_principal', label: '최소 주응력(MPa)' },
  { key: 'peak_vm_strain', label: 'VM 변형률' }, { key: 'peak_principal_stress', label: '최대 주응력 · 별칸(MPa)' },
  { key: 'min_principal_stress', label: '최소 주응력 · 별칸(MPa)' }, { key: 'peak_plastic_strain', label: '소성 변형률' },
  { key: 'peak_principal_strain', label: '최대 주변형률' }, { key: 'min_principal_strain', label: '최소 주변형률' },
]
/** 여유의 지표 축(백엔드 angles.MARGIN_AXES) — 단위가 정해져 있다 */
export const MARGIN_AXES: Array<{ key: string; label: string; unit: string }> = [
  { key: 'von_mises', label: 'Von Mises 응력', unit: 'MPa' },
  { key: 'tension_principal_stress', label: '인장 주응력', unit: 'MPa' },
  { key: 'compressive_strain', label: '압축 변형률(절댓값)', unit: '' },
  { key: 'board_strain_ue', label: '보드 변형률', unit: 'µε' },
  { key: 'effective_plastic_strain', label: '유효 소성 변형률', unit: '' },
]

export interface AnalysisFilters { include_invalid?: boolean; include_ke_jump?: boolean; config_generation?: string; thickness_axis?: string }
function filt(f: AnalysisFilters): Record<string, string | boolean> {
  const out: Record<string, string | boolean> = {}
  if (f.include_invalid) out.include_invalid = true
  if (f.include_ke_jump) out.include_ke_jump = true
  if (f.config_generation) out.config_generation = f.config_generation
  if (f.thickness_axis) out.thickness_axis = f.thickness_axis
  return out
}
export interface AnalysisHeader {
  total: number; included: number; excluded_by: Record<string, number>; excluded_ke_jump: number; include_invalid: boolean
  include_ke_jump: boolean; config_generation: string | null; generations: Array<{ config_generation: string | null; runs: number }>
  thresholds_ref: string; line: string
}
export interface Group { group_key: string; label: string | null; part_ids: number[] | null; part_key?: string | null }
export interface GroupPeak { value: number | null; part_id: number | string | null; t_peak_ms: number | null; peak_impact: number | null; ke_frac_at_impact: number | null }
export interface AngleRow {
  run_key: string; case_key: string | null; doe: string | null; report_id: string | null; pitch: number | null; roll: number | null
  direction: number[] | null; lon: number | null; lat: number | null; label: string | null; category: string | null; ke0: number | null
  peak_source: string | null; n_impacts: number | null; second_impact_ms: number | null; peaks: Record<string, Record<string, GroupPeak>>
}
export interface AngleTable {
  header: AnalysisHeader; thickness_axis: string; metrics: string[]; units: Record<string, string>; groups: Group[]
  matched: number; rows: AngleRow[]; limit: number; offset: number
}
export async function angleTable(id: string, p: { metrics: string; groups?: string; limit: number; offset: number } & AnalysisFilters): Promise<AngleTable> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/angle-table`, {
    params: { metrics: p.metrics, groups: p.groups || undefined, limit: p.limit, offset: p.offset, ...filt(p) } })
  return unwrap<AngleTable>(data)
}
export interface Distribution { n: number; min: number | null; p10: number | null; median: number | null; p90: number | null; max: number | null; mean: number | null }
export interface RankedAngle { run_key: string; case_key: string | null; doe: string | null; label: string | null; value: number; peak_impact: number | null }
export interface AngleStats {
  header: AnalysisHeader; metric: string; unit: string; groups: Group[]
  stats: {
    n: number; impacts_known: number; multi_impact: number; multi_impact_ratio: number | null
    groups: Record<string, { distribution: Distribution; top: RankedAngle[]; bottom: RankedAngle[]; by_category: Record<string, Distribution>; by_label: Record<string, Distribution>; peak_impact_counts: Record<string, number> }>
    coverage: { labels_hit: number; labels_total: number; missing_labels: string[] }
  }
}
export async function angleStats(id: string, p: { metric: string; groups?: string; top?: number } & AnalysisFilters): Promise<AngleStats> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/angle-stats`, {
    params: { metric: p.metric, groups: p.groups || undefined, top: p.top ?? 10, ...filt(p) } })
  return unwrap<AngleStats>(data)
}
export interface PeakRow {
  run_key: string; case_key: string | null; doe: string | null; group_key: string; value: number | null; part_id: number | string | null
  t_peak_ms: number | null; peak_impact: number | null; ke_frac_at_impact: number | null; n_impacts: number | null; peak_source: string | null
}
export interface PeakTable {
  header: AnalysisHeader; metric: string; unit: string; groups: Group[]; matched: number; peaks: PeakRow[]
  impacts: Array<{ run_key: string; doe: string | null; impact: number | null; t_start_ms: number | null; t_end_ms: number | null; ke_frac: number | null; group_key: string; value: number | null }>
  limit: number; offset: number
}
export async function peakTable(id: string, p: { metric: string; groups?: string; limit: number; offset: number } & AnalysisFilters): Promise<PeakTable> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/peaks`, {
    params: { metric: p.metric, groups: p.groups || undefined, limit: p.limit, offset: p.offset, ...filt(p) } })
  return unwrap<PeakTable>(data)
}
export interface Criterion {
  part_id: number | null; group_key: string | null; failure_mode: string | null; metric_axis: string; criterion_value: number; unit: string
  source_platform: string | null; source_record_id: string | null; version: string | null
}
export interface MarginRow {
  target: { part_id?: number; group_key?: string }; label?: string | null; failure_mode?: string | null; metric_axis: string; unit?: string
  status: 'ok' | 'criterion_unset' | 'group_unknown'; criterion_source?: Record<string, string | null> | null
  n?: number; value?: number | null; median?: number | null; criterion?: number | null; ratio?: number | null; median_ratio?: number | null
  exceed_ratio?: number | null; top_angles?: Array<{ run_key: string; case_key: string | null; doe: string | null; label: string | null; value: number }>
}
export interface PartMargin { header: AnalysisHeader; axes: string[]; criteria: Criterion[]; rows: MarginRow[] }
export async function partMargin(id: string, p: { metric_axis?: string } & AnalysisFilters): Promise<PartMargin> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/part-margin`, {
    params: { metric_axis: p.metric_axis || undefined, ...filt(p) } })
  return unwrap<PartMargin>(data)
}

/** 그림(svg · png) — 토큰을 실어 받아 Blob 으로(주소는 BlobImg 가 붙을 때 짓고 그려지면 바로 거둔다 — 사용자 결정 12-13 Q-a). 실패 응답(blob 안의
 *  JSON 봉투)은 풀어서 던진다 — 실패 상자가 서버 글을 읽게 */
async function imageBlob(path: string, params: Record<string, unknown>): Promise<Blob> {
  try {
    const { data } = await api.get(path, { params, responseType: 'blob' })
    return data as Blob
  } catch (e) {
    await readBlobError(e)
    throw e
  }
}
export function sphereMapBlob(id: string, p: { metric: string; group?: string; center?: boolean } & AnalysisFilters): Promise<Blob> {
  return imageBlob(`/campaigns/${encodeURIComponent(id)}/sphere-map`, {
    format: 'svg', metric: p.metric, group: p.group || undefined, center: p.center === false ? false : undefined, ...filt(p) })
}
export function siteMapBlob(id: string, p: { metric?: string; part?: string }): Promise<Blob> {
  return imageBlob(`/campaigns/${encodeURIComponent(id)}/site-map`, { format: 'svg', metric: p.metric || undefined, part: p.part || undefined })
}
export interface SiteRow {
  site_id: string; face: string | null; col: number | null; row: number | null; x_mm: number | null; y_mm: number | null
  under_category: string | null; impactor: Impactor | null; run_key: string | null; footprint_measured: boolean
  source: 'site_metrics' | 'run_report' | null
  metrics: Array<{ part: string; metric: string; value: number | null; time_ms: number | null; elem_id: number | null; ratio: number | null; criterion?: number }>
  max_ratio: number | null
}
export interface SiteTable {
  coverage: { sites: number; with_results: number; missing: string[]; by_face: Record<string, number>; footprints_are_measured: boolean; warning?: string }
  rows: SiteRow[]
}
export async function siteTable(id: string): Promise<SiteTable> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/sites`)
  return unwrap<SiteTable>(data)
}
export interface HotspotSites {
  header: AnalysisHeader; part_id: number; criterion: string | null; criteria_seen: string[]
  frame_offset: { dx: number; dy: number; dz: number; source: 'query' | 'campaign' | 'none' }
  radius_mm: number; n_clusters: number
  sites: Array<{ site: number; center_deck: number[]; n_clusters: number; n_angles: number; stress_max_distribution: Distribution
    representative: { run_key: string; case_key: string | null; doe: string | null; report_id: string | null; stress_max: number; center_deck: number[] } | null
    angles: string[] }>
  bbox: { bbox_min: number[]; bbox_max: number[] } | null
  bbox_containment: { ratio: number | null; inside: number | null; total: number; tol_mm?: number; note?: string }
  warnings: string[]
}
export async function hotspotSites(id: string, p: { part_id: number; criterion?: string; radius_mm?: number; dx?: number; dy?: number; dz?: number } & AnalysisFilters): Promise<HotspotSites> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/hotspot-sites`, {
    params: { part_id: p.part_id, criterion: p.criterion || undefined, radius_mm: p.radius_mm, dx: p.dx, dy: p.dy, dz: p.dz, ...filt(p) } })
  return unwrap<HotspotSites>(data)
}

// ── 비교 · 짝 표 · 설정 쌍 ───────────────────────────────────────────────────

export interface PartMapRow { a_pid?: number | null; b_pid?: number | null; basis: string; center_dist_mm?: number | null; size_rel_diff?: number | null; title_token_jaccard?: number | null; role?: string | null }
export interface PartMap { map_id: string; label: string | null; from_model: string; to_model: string; rows: PartMapRow[]; n_rows: number; created_at: string }
export async function importPartMap(body: { from_model: string; to_model: string; label?: string; rows: PartMapRow[] }): Promise<PartMap> {
  const { data } = await api.post('/part-maps', body)
  return unwrap<PartMap>(data)
}
export async function getPartMap(mapId: string): Promise<PartMap> {
  const { data } = await api.get(`/part-maps/${encodeURIComponent(mapId)}`)
  return unwrap<PartMap>(data)
}
export interface ComparePair { a_pid: number; b_pid: number; basis: string; role: string | null; n: number; median_ratio: number | null; top5_sum_a: number; top5_sum_b: number; top5_ratio: number | null; size: 'high' | 'mid' | 'low' | null }
export interface CompareResult {
  header: {
    common_angles: number; match: string; tol_deg: number | null; metric: string; pairs_compared: number
    size_counts: { high: number; mid: number; low: number }; top5: ComparePair[]; name_only_skipped: number; unmatched_pairs: number
    a: { campaign_id: string; header: AnalysisHeader }; b: { campaign_id: string; header: AnalysisHeader }
  }
  pairs: ComparePair[]; unmatched: Array<{ a_pid: number; b_pid: number; basis: string }>
  disappeared_parts: string[]; new_parts: string[]; part_map: { map_id: string; from_model: string; to_model: string }
}
export async function compareCampaigns(p: { a: string; b: string; part_map: string; metric: string; match: string; tol_deg?: number }): Promise<CompareResult> {
  const { data } = await api.get('/campaigns/compare', { params: { ...p, tol_deg: p.match === 'angle' ? p.tol_deg : undefined } })
  return unwrap<CompareResult>(data)
}
export interface PairRule { metrics: Array<{ metric: string; group_key: string | null; max_diff_pct: number }>; rank_corr_min: number; max_failed_pairs: number }
export interface ConfigPairs {
  old: { config_generation: string; header: AnalysisHeader }; new: { config_generation: string; header: AnalysisHeader }
  pair_rule: PairRule; common_doe: number; only_old: string[]; only_new: string[]
  pairs: Array<{ doe: string; group_key: string; metric: string; old: number | null; new: number | null; diff_pct: number | null; max_diff_pct: number; over: boolean; old_run_key: string; new_run_key: string }>
  rank_correlation: Array<{ group_key: string; metric: string; n: number; rank_corr: number | null; below_min: boolean }>
  failed_pairs: number; failed_doe: string[]; max_failed_pairs: number; rank_corr_min: number
  verdict: 'pass' | 'rerun_required' | 'no_pairs'; reasons: string[]
}
export async function configPairs(id: string, p: { old: string; new: string }): Promise<ConfigPairs> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/config-pairs`, { params: p })
  return unwrap<ConfigPairs>(data)
}

// ── 설정 한 번에 ─────────────────────────────────────────────────────────────

export interface SiteItem {
  site_id: string; face?: 'TOP' | 'BOT' | null; col?: number | null; row?: number | null; x_mm?: number | null; y_mm?: number | null
  under_category?: string | null; impactor?: Impactor | null; run_key?: string | null
  footprint?: Record<string, string | number | boolean | null> | null
  metrics?: Array<{ part: string; metric: string; value?: number | null; time_ms?: number | null; elem_id?: number | null; ratio?: number | null }> | null
}
export interface FrameOffset { dx: number; dy: number; dz: number; source?: string | null }
export const SETTING_SECTIONS = ['health_thresholds', 'required_extractions', 'part_groups', 'criteria', 'sites', 'pair_rule', 'frame_offset'] as const
export type SettingSection = typeof SETTING_SECTIONS[number]
export interface CampaignSettings {
  campaign_id: string
  sections: SettingSection[]
  health_thresholds: ThresholdBundle
  required_extractions: RequiredItem[] | null
  part_groups: Group[]
  criteria: Criterion[]
  sites: SiteItem[]
  pair_rule: PairRule | null
  frame_offset: FrameOffset | null
}
export async function getSettings(id: string): Promise<CampaignSettings> {
  const { data } = await api.get(`/campaigns/${encodeURIComponent(id)}/settings`)
  return unwrap<CampaignSettings>(data)
}
export type SettingsPatch = Partial<{
  health_thresholds: Partial<Record<ThresholdKey, number>>
  required_extractions: RequiredItem[]
  part_groups: Array<{ group_key: string; label?: string | null; part_ids: number[]; part_key?: string | null }>
  criteria: Array<Omit<Criterion, 'unit'> & { unit: string }>
  sites: SiteItem[]
  pair_rule: PairRule
  frame_offset: FrameOffset
}>
export async function patchSettings(id: string, body: SettingsPatch): Promise<{ changed: SettingSection[] }> {
  const { data } = await api.patch(`/campaigns/${encodeURIComponent(id)}/settings`, body)
  return unwrap<{ changed: SettingSection[] }>(data)
}

// ── 보고서용 묶음 ────────────────────────────────────────────────────────────

export const BUNDLE_METRICS: Record<'runs' | 'case_metrics' | 'part_peaks', { all: string[]; defaults: string[]; label: string }> = {
  runs: { all: ['pitch', 'roll'], defaults: ['pitch', 'roll'], label: '런 목록' },
  case_metrics: { all: ['max_stress', 'max_g', 'max_disp', 'min_safety_factor'], defaults: ['max_stress', 'max_g', 'max_disp', 'min_safety_factor'], label: '케이스 롤업' },
  part_peaks: { all: ['peak_stress', 'peak_strain', 'peak_g', 'peak_disp', 'peak_principal', 'min_principal', 'peak_vm_strain'], defaults: ['peak_stress', 'peak_g'], label: '파트 피크' },
}
export type BundleKind = keyof typeof BUNDLE_METRICS
export interface BundleSpec {
  tables: Array<{ kind: BundleKind; metrics?: string[]; parts?: number[] }>
  figures?: { roles?: string[]; exts?: string[] } | null
  include_invalid?: boolean
}
export interface BundleHead {
  bundle_id: string; version: number; label: string | null; campaign_ids: string[]; as_of: string; created_at: string
  basis: Record<string, unknown> & { line?: string; items?: number }; citation: Record<string, unknown>
  changes_counts: { added: number; removed: number; changed: number } | null
}
export interface BundleView extends BundleHead {
  spec: BundleSpec; tables: Array<Record<string, unknown>>; figures: Array<Record<string, unknown>>; sources: unknown
  changes: { counts: { added: number; removed: number; changed: number } } | null
  versions: Array<{ version: number; created_at: string }>; latest_version: number
  items?: { total: number; offset: number; limit: number; rows: Array<{ item_key: string; value: number | null; unit: string; source_path: string; source: Record<string, unknown> }> }
}
export interface BundleBuilt extends BundleHead { unchanged: boolean; counts: { items: number; tables: number; figures: number } }
export async function buildBundle(body: { campaign_ids: string[]; spec: BundleSpec; as_of?: string; bundle_id?: string; label?: string }): Promise<BundleBuilt> {
  const { data } = await api.post('/bundles', body)
  return unwrap<BundleBuilt>(data)
}
export async function getBundle(bundleId: string, p: { version?: number; items?: boolean; limit?: number; offset?: number } = {}): Promise<BundleView> {
  const { data } = await api.get(`/bundles/${encodeURIComponent(bundleId)}`, { params: p })
  return unwrap<BundleView>(data)
}
export async function latestBundle(campaignId: string): Promise<BundleView | null> {
  try {
    const { data } = await api.get(`/campaigns/${encodeURIComponent(campaignId)}/bundles/latest`)
    return unwrap<BundleView>(data)
  } catch (e) {
    if (axios.isAxiosError(e) && e.response?.status === 404) return null      // 이 캠페인을 담은 묶음이 아직 없다
    throw e
  }
}
export interface BundleDiff {
  bundle_id: string; from_version: number; to_version: number; counts: { added: number; removed: number; changed: number }
  added: Array<Record<string, unknown>>; removed: Array<Record<string, unknown>>; changed: Array<Record<string, unknown>>
}
export async function bundleDiff(bundleId: string, p: { from?: number; to?: number }): Promise<BundleDiff> {
  const { data } = await api.get(`/bundles/${encodeURIComponent(bundleId)}/diff`, { params: p })
  return unwrap<BundleDiff>(data)
}
