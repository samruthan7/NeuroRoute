'use client'
import { useMemo, useState } from 'react'
import Link from 'next/link'
import dynamic from 'next/dynamic'
import { useMutation, useQuery } from '@tanstack/react-query'
import { MotionConfig, motion } from 'motion/react'
import { api, post, seconds } from '@/lib/client'
import { accepted, record, terminal, type JournalEvent } from '@/lib/contracts'
import { revisions } from '@/lib/journal'
import { studioUrl } from '@/lib/navigation'
import { useExecution } from '@/lib/use-execution'
import { RetrievalInspector } from './studio-observations'
import { Details, Empty, Failure, Label, Loading } from './ui'
const Diagram = dynamic(()=>import('./diagram'),{ssr:false,loading:Loading})

const asRecord = (value:unknown) => record.safeParse(value).data ?? {}
const numeric = (value:unknown) => typeof value === 'number' ? value : undefined
function EventList({items}: {items:JournalEvent[]}) {
  if (!items.length) return <Empty>No matching journal events recorded.</Empty>
  return <ol className="event-list">{items.map((event)=><li key={event.sequence}><div><strong>{event.kind}</strong><time>{new Date(event.created_at).toLocaleTimeString()}</time></div><Details title="Event details" value={event.payload}/></li>)}</ol>
}
function Outcome({event, verified}: {event?:JournalEvent; verified:boolean}) {
  if (!event) return <p role="status">Awaiting the recorded outcome.</p>
  const data = event.payload
  const output = Object.values(asRecord(data.outputs)).map(asRecord)
  const report = asRecord(data.verification)
  const decision = asRecord(report.decision)
  const findings = asRecord(report.features).findings
  return <div className="stack"><div className="actions"><Label value={event.kind.replace('graph.','')}/><Label value={String(decision.action ?? (verified ? 'verification unavailable' : 'unverified'))}/></div>
    {typeof decision.reason === 'string' && <p>Decision reason {decision.reason.replaceAll('_',' ')}</p>}
    {Array.isArray(findings) && findings.map((value,index)=>{
      const item = asRecord(value)
      return <div className="row item" key={index}><strong>{String(item.verifier)}</strong><Label value={String(item.status)}/><span>{String(item.reason).replaceAll('_',' ')}</span></div>
    })}
    {output.map((item,index)=><div key={index}>{typeof item.answer === 'string' ? <p className="answer">{item.answer}</p> : <pre>{JSON.stringify(item,null,2)}</pre>}
      {item.citations != null && <Details title="Citations" value={item.citations}/>}</div>)}
    {typeof data.wall_ms === 'number' && <p>Recorded execution wall time {seconds(data.wall_ms)}</p>}
    <Details title="Final outcome and decision reasons" value={data}/>
  </div>
}
function exportSummary(id:string, family:string, revision:number, event:JournalEvent) {
  const verification = asRecord(asRecord(event.payload.verification).decision)
  const summary = {id,family,revision,status:event.kind.slice(6),ended_at:event.created_at,
    wall_ms:event.payload.wall_ms ?? null,verification_action:verification.action ?? null,
    verification_reason:verification.reason ?? null}
  const url = URL.createObjectURL(new Blob([JSON.stringify(summary,null,2)],{type:'application/json'}))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = 'neuroroute-'+id+'.json'
  anchor.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
export function Execution({id,section}: {id:string;section:string}) {
  const {query,journal,connection} = useExecution(id)
  const [revision,setRevision] = useState<number | undefined>()
  const cancel = useMutation({mutationFn:()=>api('graphs/' + id + '/cancel',accepted,post()),onSuccess:()=>query.refetch()})
  const definition = query.data?.definition
  const versions = useMemo(()=>definition ? revisions(definition,journal) : [],[definition,journal])
  if (query.error) return <Failure error={query.error}/>
  if (!query.data) return <Loading/>
  const current = versions.at(-1)!
  const selected = versions.find((item)=>item.graph.revision===revision) ?? current
  const revisionCursor = journal.findLast((event)=>event.kind==='graph.revised')?.sequence ?? 0
  const outcome = journal.findLast((event)=>event.sequence>revisionCursor && event.kind.startsWith('graph.') && terminal.has(event.kind.slice(6)))
  const verification = journal.filter((event)=>event.kind.startsWith('verification.'))
  const escalation = journal.filter((event)=>event.kind.startsWith('escalation.') || ['graph.revised','graph.cancelled'].includes(event.kind))
  const state = cancel.data?.status ?? outcome?.kind.slice(6) ?? query.data.status
  return <div className="stack"><section className="panel execution-strip"><div><span className="eyebrow">Execution</span><code>{id}</code></div><Label value={state}/><span role="status">{connection}</span>
    {!terminal.has(state) && <button disabled={cancel.isPending} onClick={()=>cancel.mutate()}>Cancel execution</button>}
    {outcome && <button onClick={()=>exportSummary(id,current.graph.family,current.graph.revision,outcome)}>Export summary</button>}
    <Link className="button" href={studioUrl('history',id)}>History</Link>
  </section>{cancel.error && <Failure error={cancel.error}/>}
  {section === 'graph' && <><section className="panel stack"><div className="row"><div><h2>{selected.graph.family} graph</h2><p>Current revision {current.graph.revision} · {selected.states.size}/{selected.graph.nodes.length} nodes with journal activity</p></div>
    <label>Graph revision<select value={revision ?? 'latest'} onChange={(event)=>setRevision(event.target.value==='latest' ? undefined : Number(event.target.value))}><option value="latest">Current revision</option>{versions.map((item)=><option key={item.graph.revision} value={item.graph.revision}>Revision {item.graph.revision}</option>)}</select></label></div>
    <Diagram definition={selected.graph} states={selected.states}/></section>
    <section className="panel"><h2>Final answer</h2><Outcome event={outcome} verified={current.graph.verify_answer}/></section></>}
  {section === 'routing' && <Routing value={query.data.routing}/>}
  {section === 'verification' && <><section className="panel stack"><h2>Verification findings</h2><p>Structural validity and factual correctness are separate checks. Numerical answer reliability is unset. Semantic acceptance is disabled. A withheld answer may still be correct.</p>
    <Outcome event={outcome} verified={current.graph.verify_answer}/><EventList items={verification}/></section>
    {current.graph.family === 'evidence' && <RetrievalInspector id={id} active={!terminal.has(state)}/>}</>}
  {section === 'escalation' && <section className="panel stack"><h2>Escalation journal</h2><p>Initial route {versions[0].graph.family}. Current revision {current.graph.revision}. A structural improvement can remain unverified.</p><EventList items={escalation}/><Outcome event={outcome} verified={current.graph.verify_answer}/></section>}
  {section === 'resources' && <ResourceEvents journal={journal} outcome={outcome}/>}
  </div>
}
export function Routing({value}: {value:unknown}) {
  const routing = asRecord(value)
  const decision = asRecord(routing.decision)
  const candidates = asRecord(decision.candidates)
  return <section className="panel stack"><h2>Routing decision</h2><p>Correctness estimates describe candidate routes. Calibrated answer confidence is unavailable.</p>
  <div className="fact-grid"><div><span>Selected component</span><strong>{String(decision.selected ?? routing.selected ?? 'Unavailable')}</strong></div><div><span>Policy</span><strong>{String(routing.policy ?? routing.mode ?? 'Unavailable')}</strong></div><div><span>Policy record version</span><strong>{String(routing.version ?? 'Unavailable')}</strong></div></div>
  {typeof decision.explanation === 'string' && <p>{decision.explanation}</p>}
  {Object.keys(candidates).length > 0 && <div className="table-scroll"><table><caption>Predicted candidate values</caption><thead><tr>{['Component','Eligible','Correctness estimate','Latency','Utility','Compute proxy','Budget feasible','Model switch','Reason codes'].map((heading)=><th key={heading}>{heading}</th>)}</tr></thead><tbody>{Object.entries(candidates).map(([key,item])=>{
    const candidate = asRecord(item)
    return <tr key={key}><th scope="row">{key}</th><td>{String(candidate.eligible ?? 'Unavailable')}</td><td>{String(candidate.correctness ?? 'Unavailable')}</td><td>{seconds(numeric(candidate.latency))}</td><td>{String(candidate.utility ?? 'Unavailable')}</td><td>{String(candidate.compute ?? 'Unavailable')}</td><td>{String(candidate.budget_feasible ?? 'Unavailable')}</td><td>{String(candidate.switch_required ?? 'Unavailable')}</td><td>{Array.isArray(candidate.reason_codes) ? candidate.reason_codes.join(', ') : 'Unavailable'}</td></tr>
  })}</tbody></table></div>}
  <Details title="Structured decision, runtime and artifact versions" value={routing}/></section>
}
function ResourceEvents({journal,outcome}: {journal:JournalEvent[];outcome?:JournalEvent}) {
  const measured = journal.filter((event)=>event.payload.telemetry != null)
  const attempts = measured.flatMap((event)=>{
    const telemetry = asRecord(event.payload.telemetry)
    return Array.isArray(telemetry.attempts) ? telemetry.attempts.map((attempt,index)=>({
      id:event.node_id, key:event.sequence+'-'+index, timing:asRecord(asRecord(attempt).timing),
    })) : []
  })
  const start = journal.find((event)=>event.kind==='graph.started')
  const interval = start && outcome ? Date.parse(outcome.created_at)-Date.parse(start.created_at) : undefined
  const strong = attempts.filter(({timing})=>timing.model==='qwen2.5:7b' && timing.provider_request_dispatched===true).length
  const observedTokens = (field:string) => {
    const values = attempts.flatMap(({timing})=>typeof timing[field] === 'number' ? [timing[field]] : [])
    return values.length ? values.reduce((sum,value)=>sum+value,0)+' ('+values.length+' observed attempts)' : 'Unavailable'
  }
  return <section className="panel stack"><h2>Execution resource measurements</h2>
  <div className="fact-grid">
    <div><span>Journal interval · first start to outcome</span><strong>{seconds(interval)}</strong></div>
    <div><span>Final executor wall time</span><strong>{seconds(numeric(outcome?.payload.wall_ms))}</strong></div>
    <div><span>Observed input tokens</span><strong>{observedTokens('input_tokens')}</strong></div>
    <div><span>Observed output tokens</span><strong>{observedTokens('output_tokens')}</strong></div>
    <div><span>Observed Qwen 7B dispatches</span><strong>{strong}</strong></div>
  </div>
  {attempts.length > 0 && <div className="table-scroll"><table><caption>Recorded provider and adapter attempts</caption>
    <thead><tr>{['Node','Model','Wall time','Provider load','Input tokens','Output tokens','Generation tokens/s'].map((field)=><th key={field}>{field}</th>)}</tr></thead>
    <tbody>{attempts.map(({id,key,timing})=><tr key={key}><th scope="row">{id}</th><td>{String(timing.model ?? 'Unavailable')}</td>
      <td>{seconds(numeric(timing.wall_ms))}</td><td>{seconds(typeof timing.load_ns==='number'?timing.load_ns/1e6:undefined)}</td>
      <td>{String(timing.input_tokens ?? 'Unavailable')}</td><td>{String(timing.output_tokens ?? 'Unavailable')}</td>
      <td>{typeof timing.generation_tokens_per_second==='number' ? timing.generation_tokens_per_second.toFixed(1) : 'Unavailable'}</td></tr>)}</tbody></table></div>}
  <p>Component timings can overlap. The journal interval includes revisions. Model observations and component timing records are available below.</p>
  <EventList items={measured}/>
  <Link href="/studio/benchmark">Explore historical measurements</Link></section>
}
export function DirectRun({id}: {id:string}) {
  const run = useQuery({queryKey:['run',id],queryFn:({signal})=>api('runs/'+id,record,{signal}),refetchInterval:(state)=>state.state.error || terminal.has(String(state.state.data?.status)) ? false : 1200})
  const telemetry = useQuery({queryKey:['run-telemetry',id],queryFn:({signal})=>api('runs/'+id+'/telemetry',record,{signal}),enabled:terminal.has(String(run.data?.status))})
  if (run.error) return <Failure error={run.error}/>
  if (!run.data) return <Loading/>
  const result = asRecord(run.data.result)
  return <MotionConfig reducedMotion="user"><motion.section initial={{opacity:.85}} animate={{opacity:1}} className="panel stack"><h2>Direct component run</h2><Label value={String(run.data.status)}/>
    {typeof result.answer === 'string' && <p className="answer">{result.answer}</p>}
    <Details title="Run result" value={run.data}/>{telemetry.data && <Details title="Observed attempt telemetry" value={telemetry.data}/>}
    {telemetry.error && <Failure error={telemetry.error}/>}</motion.section></MotionConfig>
}
