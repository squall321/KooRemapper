import { defineConfig, mergeConfig } from 'vitest/config'
import viteConfig from './vite.config'

// 단위 시험(vitest) — 앱과 같은 별칭(@/) · 플러그인을 쓰고, 화면 조각은 jsdom 에서 그린다. 시험 파일은 src/**/*.test.ts(x)
export default mergeConfig(viteConfig, defineConfig({
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    restoreMocks: true,
  },
}))
