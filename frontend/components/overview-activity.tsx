'use client'

import { useQueries, useQuery } from '@tanstack/react-query'
import { Activity, BarChart3, ShieldCheck } from 'lucide-react'
import { z } from 'zod'
import { api, seconds } from '@/lib/client'
import { history, record, terminal } from '@/lib/contracts'
import { Empty, Failure, Loading } from './ui'

const telemetry = z.object({events:z.array(z.object({kind:z.string(),payload:record}))})
const asRecord = (value:unknown) => record.safeParse(value).data ?? {}

function Distribution({values,ceiling}: {values:[string,number][];ceiling:number}) {
  return <ul className="distribution">{values.map(([label,count])=><li key={label}>
    <span>{label}</span><strong>{count}</strong><progress max={Math.max(1,ceiling)} value={count} aria-label={label}/>
  </li>)}</ul>
}

export function OverviewActivity() {
  const query = useQuery({queryKey:['overview-history'],queryFn:({signal})=>api('graphs?limit=12',history,{signal}),refetchInterval:15000})
  const recent = query.data ?? []
  const sample = recent.filter(row=>terminal.has(row.status)).slice(0,4)
  const observations = useQueries({queries:sample.map(row=>({
    queryKey:['overview-telemetry',row.id],
    queryFn:({signal}: {signal:AbortSignal})=>api('graphs/'+row.id+'/telemetry',telemetry,{signal}),
    staleTime:60000,
  }))})
  if (query.error) return <Failure error={query.error}/>
  if (!query.data) return <Loading/>
  const policyCounts = new Map<string,number>()
  for (const row of recent) {
    const policy = row.policy ?? 'Unreported'
    policyCounts.set(policy,(policyCounts.get(policy) ?? 0)+1)
  }
  const summaries = observations.map(query=>query.data?.events.findLast(event=>event.kind.startsWith('graph.') && terminal.has(event.kind.slice(6)))?.payload)
  const observationsPending = observations.some(query=>query.isPending)
  const observationsFailed = observations.filter(query=>query.isError).length
  const timings = summaries.flatMap((payload,index)=>typeof payload?.wall_ms==='number' && payload.wall_ms>=0 ? [{id:sample[index].id,time:payload.wall_ms}] : [])
  const latencyMax = Math.max(1,...timings.map(({time})=>time))
  const checks = new Map<string,number>()
  summaries.forEach((payload)=>{
    const action = asRecord(asRecord(payload?.verification).decision).action
    if (typeof action==='string') checks.set(action,(checks.get(action) ?? 0)+1)
  })
  return <section className="stack overview-activity" aria-labelledby="overview-activity">
    <div className="dashboard-heading"><div><h2 id="overview-activity">Execution activity</h2><p>Recent workspace graph executions</p></div><span>{recent.length} records</span></div>
    <div className="analytics-grid">
      <section className="panel stack"><h3><BarChart3 size={17}/> Routing distribution</h3>
        {recent.length ? <Distribution values={[...policyCounts]} ceiling={recent.length}/> : <Empty>No recorded executions.</Empty>}
        <small>Up to 12 recent graph records.</small>
      </section>
      <section className="panel stack"><h3><Activity size={17}/> Execution latency</h3>
        {timings.length ? <ul className="distribution">{timings.map(({id,time})=><li key={id}><code>{id.slice(0,8)}</code><strong>{seconds(time)}</strong><progress max={latencyMax} value={time} aria-label={'Executor wall time for '+id.slice(0,8)}/></li>)}</ul>
          : observationsPending ? <Loading/> : <Empty>No measured latency in this sample.</Empty>}
        <small>Executor wall time from up to four recent terminal graphs.</small>
      </section>
      <section className="panel stack"><h3><ShieldCheck size={17}/> Verification outcomes</h3>
        {checks.size ? <Distribution values={[...checks]} ceiling={sample.length}/> : observationsPending ? <Loading/> : <Empty>No recorded decisions in this sample.</Empty>}
        <small>{summaries.filter(Boolean).length} terminal summaries loaded.</small>
        {observationsFailed>0 && <small role="status">{observationsFailed} summaries could not be loaded.</small>}
      </section>
    </div>
  </section>
}
