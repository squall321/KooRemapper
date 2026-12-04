// 시험이 읽는 카탈로그(vitest 별칭 @opeditor-catalog — vitest.config.ts · KOORM_CATALOG_JSON 으로 다른 판) — 앱은 이 모듈을 들이지 않는다
declare module '@opeditor-catalog' {
  const data: { operations: import('@/shared/api/types').OperationDetail[] }
  export default data
}
/** 시험이 다른 판의 카탈로그(KOORM_CATALOG_JSON)를 읽는가 — 그러면 경고 표는 견주지 않고 찍기만 한다 */
declare const __OPEDITOR_CATALOG_OVERRIDE__: boolean
