import { fileURLToPath } from 'node:url'
import { mergeConfig, defineConfig, configDefaults } from 'vitest/config'
import viteConfig from './vite.config.ts'

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      include: ['src/**/__tests__/*.spec.ts', 'src/**/*.spec.ts'],
      exclude: [...configDefaults.exclude, 'e2e/**', 'legacy_react_src/**'],
      root: fileURLToPath(new URL('./', import.meta.url)),
    },
  }),
)
