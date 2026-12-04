import path from 'node:path'
import { defineConfig, mergeConfig } from 'vitest/config'
import viteConfig from './vite.config'

// 단위 시험(vitest) — 앱과 같은 별칭(@/) · 플러그인을 쓰고, 화면 조각은 jsdom 에서 그린다. 시험 파일은 src/**/*.test.ts(x)
// @opeditor-catalog — op 편집기 시험이 읽는 카탈로그(platform/core 의 정본). KOORM_CATALOG_JSON 으로 다른 판(예: C++ 가지의 것)을 준다
const catalogOverride = process.env.KOORM_CATALOG_JSON || ''
export default mergeConfig(viteConfig, defineConfig({
  resolve: { alias: { '@opeditor-catalog': catalogOverride || path.resolve(__dirname, '../core/kooremapper_core/catalog_data.json') } },
  define: { __OPEDITOR_CATALOG_OVERRIDE__: JSON.stringify(!!catalogOverride) },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    restoreMocks: true,
  },
}))
