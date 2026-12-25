/** The sidebar's page until the Workbench is built: its name, with nothing loaded from anywhere. */
export function placeholderPage(): string {
  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'" />
    <title>Workbench</title>
  </head>
  <body>
    <p>iamsupercb Workbench</p>
  </body>
</html>`
}
