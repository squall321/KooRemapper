// 부착 검토 API — 이웃이 바뀌었는데 그대로 둔 덱 전용 부품의 검토 · 쓸 덱 정하기 · 옮긴 안 짓기 · 묶일 자리 세기
import { api, unwrap } from './client'
import type { DeriveResult } from './types'

/** 그대로 둔 부품 하나와, 닿은 이웃이 새 판에서 한 일. */
export interface AttachmentRow {
  pid: number; name: string; why: string | null
  with: { pid: number; name: string | null; action: string | null; translation: number[] | null; rotation_deg: number | null }[]
}
export interface AttachmentMove { pid: number; leader: number | null; offset_mm: number[]; with: number[] }
/** 같은 앞 세션 · 같은 새 판에서 지은 안 하나. deck 은 입력 덱이 딱 하나가 아니면 null(decks 는 그 수), stay 는 이 안에서도 그대로 둔 부품. */
export interface AttachmentCandidate {
  session_id: string; name: string; label: string; moves: AttachmentMove[]; stay: number[]
  job: { id: string; state: string; detail: string | null } | null
  deck: { file_id: number; filename: string; sha256: string } | null; decks: number
  chosen: boolean; review: { note: string; at: string; stale: boolean } | null
}
export interface AttachmentReviewData {
  session_id: string; status: 'none' | 'pending' | 'chosen'; why: string | null; unread: boolean; rows: AttachmentRow[]
  inherited: { session_id: string | null; pid: number; with: number[] }[]; can_choose: boolean; candidates: AttachmentCandidate[]
}
export async function attachmentReview(sessionId: string): Promise<AttachmentReviewData> {
  return unwrap<AttachmentReviewData>((await api.get(`/sessions/${sessionId}/attachment-review`)).data)
}
export async function chooseAttachment(sessionId: string, deckSha256: string, note: string): Promise<AttachmentReviewData> {
  return unwrap<AttachmentReviewData>((await api.post(`/sessions/${sessionId}/attachment-review`, { deck_sha256: deckSha256, note })).data)
}
export async function buildMoved(sessionId: string, move: { pid: number; leader: number | null; offset_mm: number[] }): Promise<DeriveResult> {
  return unwrap<DeriveResult>((await api.post(`/sessions/${sessionId}/attachment-review/follow`, { moves: [move] })).data)
}

/** 덱의 기하에서 센 수 — tied 는 기준 면 위에 놓인 절점, lost 는 원본에서는 놓였는데 벗어난 절점. */
export interface TiedCounts {
  nodes: number; tied: number; outside: number; lost: number; moved: number; max_gap_mm: number | null
  overlap_mm2: number; footprint_mm2: number; outside_nids: number[]; lost_nids: number[]
}
/** 위에서 본 윤곽(기준 면 faces · 옮길 부품의 면 own)과 절점 [번호, x, y, 떨어진 거리]. 절점이 아주 많으면 null. */
export interface TiedDrawing { faces: number[][][]; own: number[][][]; nodes: [number, number, number, number | null][] }
export interface TiedFaces {
  pid: number; leader: number; tie_ratio: number; reason: string | null; notes: string[]
  tie: { contact: number; type: string; slave: number; masters: number[] } | null
  source: { counts: TiedCounts; drawing: TiedDrawing | null } | null
  decks: { session_id: string; counts: TiedCounts | null; drawing: TiedDrawing | null; reason: string | null }[]
  preview: {
    leader: number | null; counts: TiedCounts | null; reason: string | null
    suggestion: { offset_mm: number[]; outside: number; max_gap_mm: number; max_shift_mm: number; budget_reached: boolean } | null
  } | null
}
export async function attachmentFaces(sessionId: string, pid: number, leader: number): Promise<TiedFaces> {
  return unwrap<TiedFaces>((await api.get(`/sessions/${sessionId}/attachment-review/faces`, { params: { pid, leader } })).data)
}
