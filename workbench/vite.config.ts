import { builtinModules } from 'node:module'
import { defineConfig } from 'vite'

export default defineConfig({
  build: {
    target: 'node22',
    minify: false,
    lib: {
      entry: 'src/extension.ts',
      formats: ['cjs'],
      fileName: () => 'extension.cjs',
    },
    rolldownOptions: {
      external: ['vscode', /^node:/, ...builtinModules],
    },
  },
})
