# workbench

A VS Code extension that adds a sidebar. It is a skeleton: the sidebar shows its name and does nothing yet. It
activates in a window that has `fortress.code-workspace`.

```bash
npm ci              # install
npm test            # node --test
npm run typecheck   # tsc
npm run build       # type check, then build into dist/
```

`src/core/` holds plain TypeScript with no `vscode` import, so Node tests can cover it.
