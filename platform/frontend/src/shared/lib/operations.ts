// 오퍼레이션 한글 이름 · 분류 — 오퍼레이션 목록 · 세션의 실행 칸 · 작업 화면이 같은 표를 쓴다(없으면 카탈로그 summary 로)
import type { OperationSummary } from '@/shared/api/types'

export const CAT_LABEL: Record<string, string> = {
  material: '재료', deform: '변형 · 전처리', core: '코어 · 매핑', mesh: '메쉬',
  analysis: '해석 · 솔버', bc: '하중 · 경계 · 접촉', model: '모델 · 정보',
  inspect: '검사 · 그림',
}
export const CAT_ORDER = ['material', 'deform', 'core', 'mesh', 'analysis', 'bc', 'model', 'inspect']

// 비전문가용 한국어 요약. 없으면 API의 summary 로 폴백 → 기능이 늘어도 자동 노출.
export const OP_KO: Record<string, string> = {
  cclip: '육면체 파트를 C형 스프링 클립(쉘)으로 치환 — F-δ 데이터로 강성 보정 후 눌린 상태+초기응력으로 출력',
  modelmeta: 'K파일 구조화 메타 추출 — 파트별 표면적·부피·정사영·재료(카드+DB)·접촉 connectivity를 JSON으로',
  matdb: '525종 DB에서 부품 재료를 자동으로 찾아 교체',
  matswap: '특정 재료 정의를 다른 재료로 치환',
  prestress: '조립 굽힘 응력을 해석 시작점으로 반영',
  warpage: '제조·조립에서 생긴 휨(워피지)을 모델에 반영',
  bend: '지정한 곡률로 모델을 굽히기',
  formstrain: '성형 이력에 의한 변형·경화 반영',
  strain: '초기 변형 상태를 모델에 부여',
  indent: '국부 압입(인덴트) 형상 반영',
  squeeze: '조립 압착 상태 반영',
  assemble: '여러 파트를 조립 위치로 결합',
  map: '굽은/평평 메시 사이로 결과·상태를 매핑',
  shellmap: '셸 요소 간 데이터 매핑',
  unfold: '굽은 형상을 평평하게 펼치기',
  generate: '기본 형상(토러스 등) 메시 생성',
  'generate-var': '치수를 바꿔가며 형상 자동 생성',
  offset: '벽 두께를 줄이거나 늘려 반영(살파기)',
  refine: '요소를 더 잘게 나누어 정밀도 향상',
  elform: '요소 정식(formulation) 변경',
  disconnect: '붙어있는 파트를 분리',
  convert: '요소·포맷 변환',
  export_solver: 'Abaqus · ANSYS · Gmsh · OpenRadioss 파일로 내보내기 — 카드마다의 결과를 보고로',
  restack: '적층(스택) 구성 재정렬',
  wrap: '표면을 감싸는 메시 생성',
  update: '변경 사항을 모델에 반영·갱신',
  iga: '등기하 해석(IGA)용 변환',
  'extract-surface': '솔리드에서 겉면(셸)만 추출',
  tetremesh: 'gmsh 기반 사면체 재메시',
  meshfix: 'gmsh 기반 결함 메시 보정',
  cnrb2solid: '구속 강체(CNRB)를 솔리드로 변환',
  cnrb2spring: 'CNRB 체결점을 유격 discrete beam 조인트로 분할',
  merge: '메시·파트 병합',
  strip: '불필요 카드·요소 제거',
  load: '하중·초기속도 등 부여',
  boundary: '구속·경계조건 설정',
  rbe: 'RBE/강체 연결 정의',
  contact: '접촉 카드 설정',
  relax: '초기 응력 완화(동적 완화)',
  stabilize: '수치 안정화 설정',
  database: '결과 출력(database) 카드 설정',
  hfdamp: '고주파 진동 감쇠 설정',
  explicit: 'explicit 낙하·충격 해석 제어',
  implicit: 'implicit 정적/준정적 해석 제어',
  modal: '고유진동수·모드 해석 설정',
  ale: '유체-구조(ALE) 설정',
  optimize: '설계 최적화 카드 설정',
  battery: '배터리 셀 모델링 설정',
  info: '노드·요소·파트 등 모델 정보 조회',
  // 12-03 — 카탈로그 summary 를 바탕으로 더한 열일곱
  'linkage-fit': '접힌 덱에서 군별 강체 변환(축·각·피벗)을 역산하고 피벗 산포를 보고',
  foldsurface: '접힘 곡면(평면 elastica) 중심선 생성 — 최소 곡률반경을 목표로',
  stackwrap: '적층을 EI 중립축 기준으로 옮겨 기준 셸에 감기',
  applyfold: 'linkage-fit 이 적은 군별 변환을 덱에 적용(빠지는 절점 없이)',
  refshell: '2D 곡선을 폭 방향으로 쓸어 기준 셸(QUAD4) 덱 생성',
  neutralaxis: '적층 단면의 중립축·굽힘강성 계산(읽기 전용 보고)',
  section: '메시를 평면으로 잘라 단면 그림 · 매니페스트 생성',
  surfview: '자유면만 뽑아 겉모습 그림 생성',
  stackdiagram: '파트별 층 모식도 그리기(중립축·기하 중심면 함께)',
  'cleanup-nodes': '아무것도 참조하지 않는 절점을 보고하거나 지우기',
  'extract-parts': '고른 파트만 담은 덱 만들기 — ID·칸 폭·줄바꿈 유지, 빠진 참조 보고',
  id_floor: 'StepForge 파트 조각의 시작 번호 발행(덱 최대값 + 1)',
  rebind_entities_after_remesh: '재메시한 덱에 세트·하중·접촉 등 얹은 블록의 ID 다시 잇기',
  cad_solid_merge_to_deck: 'StepForge 파트 조각(.k + 맵)을 기존 덱에 끼워 넣기',
  place_fragment: '부품 앱이 낸 조각 덱을 파트 자리에 넣기(번호 · 자리 · 단위 · 참조)',
  pressmap: '겹쳐 그려진 폼 · 테이프를 자리 높이에 맞춰 누르고 초기응력 적기',
  prestressgate: '초기응력이 이력과 맞는지 해석 앞에서 확인(빠짐 · 낡음)',
  relaxbundle: '이완 전 — 눌린 부품과 이웃만 잘라 균형을 푸는 작은 덱 내기',
  relaxjudge: '이완 뒤 — 솔버 출력으로 정말 풀렸는지 판정하기(합격 · 불합격 · 판정 못 함)',
  statetransfer: '판정 뒤 — 풀린 상태(dynain)를 낙하 덱의 고른 부품에 옮기기',
  deck_variants: '설계 후보마다 덱 하나씩 짓기(모핑 · 두께 · 간격 · 마찰 · 재질)',
  apply_carryover_plan: 'StepForge 이월 계획을 덱에 적용 — 유지·강체 이동·모핑·재메시·삭제',
  stcx_fullangle_drop: '전각도 낙하 해석을 stcx 클러스터에 제출',
  postprocess: 'stcx 해석이 끝나면 결과 리포트를 받아 반입(예약)',
}

/** 한글 이름(없으면 summary · 그것도 없으면 이름). */
export function opLabel(name: string, summary?: string): string {
  return OP_KO[name] ?? summary ?? name
}

/** 목록에 쓰는 짧은 이름 — 한글 이름에서 줄표 앞까지(「525종 DB에서 부품 재료를 자동으로 찾아 교체」). */
export const opTitle = (name: string, summary?: string) => opLabel(name, summary).split(' — ')[0]

/** 분류 차례대로 묶는다 — 모르는 분류는 뒤에. */
export function groupOps<T extends Pick<OperationSummary, 'category'>>(ops: T[]): [string, T[]][] {
  const by: Record<string, T[]> = {}
  for (const o of ops) (by[o.category] ??= []).push(o)
  const order = [...CAT_ORDER.filter((c) => by[c]), ...Object.keys(by).filter((c) => !CAT_ORDER.includes(c))]
  return order.map((c) => [c, by[c]])
}
