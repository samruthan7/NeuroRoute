'use client'
import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api, ApiError } from './client'
import { snapshot, terminal, type JournalEvent } from './contracts'
import { consume } from './journal'

export function useExecution(id: string) {
  const query = useQuery({ queryKey: ['execution', id], queryFn: ({ signal }) => api('graphs/' + id, snapshot, {signal}) })
  const [journal, setJournal] = useState<JournalEvent[]>([])
  const [connection, setConnection] = useState('Connecting')
  const exists = Boolean(query.data)
  const refetch = query.refetch
  useEffect(() => {
    if (!exists) return
    const controller = new AbortController()
    let cursor = 0
    let retry = 0
    let timer: ReturnType<typeof setTimeout> | undefined
    async function subscribe() {
      try {
        const response = await fetch('/api/studio/graphs/' + id + '/events', {
          signal: controller.signal, headers: {'Last-Event-ID': String(cursor)}, cache: 'no-store',
        })
        if ([401,403,404].includes(response.status)) throw new ApiError(response.status)
        if (!response.ok || !response.body) throw new Error('Stream unavailable')
        setConnection('Live journal')
        const settled = await consume(response.body, id, cursor, (event) => {
          cursor = event.sequence
          retry = 0
          setJournal((previous) => [...previous, event])
        })
        if (controller.signal.aborted) return
        const current = await refetch()
        if (controller.signal.aborted) return
        if ((current.data && terminal.has(current.data.status) && cursor >= current.data.event_cursor) || (settled && !current.data)) {
          setConnection('Journal complete')
          return
        }
        throw new Error('Stream interrupted')
      } catch (error) {
        if (controller.signal.aborted) return
        if (error instanceof ApiError) {
          setConnection(error.message)
          return
        }
        setConnection('Disconnected · reconnecting')
        void refetch()
        timer = setTimeout(subscribe, Math.min(8000, 500 * 2 ** retry++))
      }
    }
    void subscribe()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [id, exists, refetch])
  return { query, journal, connection }
}
