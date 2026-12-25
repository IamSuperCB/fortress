# chromium

A Manifest V3 browser extension built with Vite and React. It has a popup that shows its name and asks for no
permissions.

```bash
npm ci              # install
npm test            # node --test
npm run typecheck   # tsc
npm run build       # type check, then build into dist/
```

To try it, open `chrome://extensions`, turn on developer mode and load `chromium/dist` unpacked.

`public/LICENSE.txt` is a copy of the repository's `LICENSE`, so that each build includes it.
