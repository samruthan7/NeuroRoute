export const sections = [
  ['overview','Overview'], ['playground','Execution Playground'], ['graph','Graph Studio'],
  ['routing','Routing Intelligence'], ['verification','Verification Inspector'],
  ['escalation','Escalation Timeline'], ['benchmark','Benchmark Laboratory'],
  ['resources','Resource Analytics'], ['history','Execution History'], ['evidence','Evidence'], ['settings','Settings'],
] as const
export function studioUrl(section: string, execution?: string) {
  return '/studio/' + section + (execution ? '?execution=' + encodeURIComponent(execution) : '')
}
