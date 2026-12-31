/** The command that switches a vendor on for a profile. It keeps the ones already on, since
 * `config set` replaces the list. */
export function enabling(app: string, profile: string, enabled: string[], vendor: string): string {
  // What the page was told may be older than what is on now, and already hold it.
  const names = [...new Set([...enabled, vendor])].map((name) => JSON.stringify(name)).join(', ')
  return `${app} -p ${profile} config set vendors --json '{"enabled": [${names}]}'`
}
