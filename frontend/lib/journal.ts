import { graph, journalEvent, terminal, type Graph, type JournalEvent } from './contracts'

export function decodeEvent(frame: string, id: string, cursor: number) {
  const fields = frame.split(/\r?\n/)
  const sequence = Number(fields.find((line) => line.startsWith('id:'))?.slice(3))
  const data = fields.filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trimStart()).join('\n')
  if (!data || sequence <= cursor) return
  const event = journalEvent.parse(JSON.parse(data))
  if (event.graph_id !== id || sequence !== event.sequence || sequence !== cursor + 1) throw new Error('Unexpected journal sequence.')
  return event
}

export async function consume(stream: ReadableStream<Uint8Array>, id: string, cursor: number, receive: (event: JournalEvent) => void) {
  const reader = stream.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let settled = false
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) return settled
      buffer += decoder.decode(value, {stream: true})
      let separator = /\r?\n\r?\n/.exec(buffer)
      while (separator) {
        const event = decodeEvent(buffer.slice(0, separator.index), id, cursor)
        buffer = buffer.slice(separator.index + separator[0].length)
        if (event) {
          cursor = event.sequence
          receive(event)
          if (event.kind.startsWith('graph.')) settled = terminal.has(event.kind.slice(6))
        }
        separator = /\r?\n\r?\n/.exec(buffer)
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
export function revisions(initial: Graph, events: JournalEvent[]) {
  const versions = [{ graph: initial, states: new Map<string, JournalEvent>() }]
  let active = versions[0]
  for (const event of events) {
    if (event.kind === 'graph.revised') {
      const definition = graph.parse(event.payload.definition)
      const retained = Array.isArray(event.payload.retained) ? event.payload.retained : []
      active = { graph: definition, states: new Map([...active.states].filter(([id]) => retained.includes(id))) }
      versions.push(active)
    } else if (event.node_id && event.kind.startsWith('node.')) {
      active.states.set(event.node_id, event)
    }
  }
  return versions
}
export function layout(definition: Graph) {
  const depths = new Map<string, number>()
  const lanes = new Map<number, number>()
  const nodesById = new Map(definition.nodes.map((node) => [node.id, node]))
  function depth(id: string, visited = new Set<string>()): number {
    if (depths.has(id)) return depths.get(id)!
    if (visited.has(id)) throw new Error('Invalid cyclic graph.')
    const dependencies = nodesById.get(id)?.dependencies
    if (!dependencies) throw new Error('Unknown graph dependency.')
    const next = new Set([...visited, id])
    const value = Math.max(0, ...dependencies.map((parent) => depth(parent, next) + 1))
    depths.set(id, value)
    return value
  }
  return definition.nodes.map((node) => {
    const column = depth(node.id)
    const lane = lanes.get(column) ?? 0
    lanes.set(column, lane + 1)
    return { node, position: { x: column * 220, y: lane * 94 } }
  })
}
