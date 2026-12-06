'use client'
import { useEffect, useState } from 'react'
import dynamic from 'next/dynamic'
import Link from 'next/link'
import { ArrowLeft, ArrowRight, Download, Pause, Play } from 'lucide-react'
import { filterCandidate, stateAt, type Trace } from '@/lib/recorded-studio'
import { record } from '@/lib/contracts'
import { Details, Empty, Label, Loading } from './ui'

const Diagram = dynamic(()=>import('./diagram'),{ssr:false,loading:Loading})
const demo = [
  ['R1','Computational components','Inspect model, symbolic and retrieval nodes.','retrieval'],
  ['R2','Dynamic routing','Compare learned and capability decisions and candidate estimates.','learned'],
  ['R3','Verification and uncertainty','Inspect an exact check or a decision to abstain.','symbolic'],
  ['R4','Latency and compute','Inspect adapter attempts and available provider timing and tokens.','stronger'],
  ['R5','Escalation','Step through the larger-model, retrieval or symbolic revision.','stronger'],
  ['R6','Held-out comparison','Explore five frozen benchmark policies and the open performance gate.',''],
] as const

type Availability = {status:string;checkedAt?:string;models?:boolean|null}
const numeric = (value:unknown) => typeof value==='number' ? value : null
const display = (value:number|null,unit:string) => value===null ? 'Unavailable' : value.toLocaleString(undefined,{maximumFractionDigits:2})+unit
function Measurements({events}: {events:Trace['events']}) {
  const attempts = events.flatMap(event=>Array.isArray(event.payload.attempts) ? event.payload.attempts.flatMap((raw,index)=>{
    const parsed = record.safeParse(raw)
    return parsed.success ? [{key:event.sequence+'-'+index,node:event.node_id,timing:parsed.data}] : []
  }) : [])
  const verification = events.flatMap(event=>Array.isArray(event.payload.findings) ?
    event.payload.findings.flatMap(raw=>{
      const value = numeric(record.safeParse(raw).data?.wall_ms)
      return value===null ? [] : [value]
    }) : [])
  const strong = attempts.filter(({timing})=>timing.model==='qwen2.5:7b' && timing.provider_request_dispatched===true).length
  return <section className="panel stack"><h3>Recorded measurements through this step</h3>
    <p>Verification time {display(verification.length?verification.reduce((sum,value)=>sum+value,0):null,' ms')} · Observed 7B dispatches {attempts.length?strong:'Unavailable'}</p>
    {attempts.length ? <div className="table-scroll" tabIndex={0} role="region" aria-label="Recorded attempt measurements"><table>
      <thead><tr>{['Node','Model','Wall time','Loading','Generation','Input tokens','Output tokens'].map(name=><th key={name} scope="col">{name}</th>)}</tr></thead>
      <tbody>{attempts.map(({key,node,timing})=><tr key={key}><th scope="row">{node ?? 'Unavailable'}</th><td>{String(timing.model ?? 'Unavailable')}</td>
        <td>{display(numeric(timing.wall_ms),' ms')}</td><td>{display(typeof timing.load_ns==='number'?timing.load_ns/1e6:null,' ms')}</td>
        <td>{display(typeof timing.generation_ns==='number'?timing.generation_ns/1e6:null,' ms')}</td>
        <td>{display(numeric(timing.input_tokens),'')}</td><td>{display(numeric(timing.output_tokens),'')}</td></tr>)}</tbody>
    </table></div> : <Empty>No measured attempts at this step.</Empty>}
    <p>Host utilization, monetary cost and energy are unavailable for these recorded traces.</p>
  </section>
}
function AvailabilityPanel() {
  const [value,setValue] = useState<Availability | null>(null)
  const [lastReady,setLastReady] = useState('')
  const [refresh,setRefresh] = useState(0)
  useEffect(()=>{
    const controller = new AbortController()
    fetch('/api/public-status',{signal:controller.signal}).then(result=>{
      if (!result.ok) throw new Error('Status unavailable')
      return result.json()
    }).then((status:Availability)=>{
      setValue(status)
      if (status.status==='ready' && status.checkedAt) setLastReady(status.checkedAt)
    }).catch(()=>{if(!controller.signal.aborted)setValue({status:'unavailable'})})
    return ()=>controller.abort()
  },[refresh])
  return <section className="panel callout-row"><div><h2>Recorded demonstration available</h2>
    <p role="status">{value===null ? 'Checking service status…' : value.status==='ready' ? 'Live backend ready · private workspaces only'
      : value.status==='not_configured' ? 'Live availability is not configured for this public deployment.' : 'Live backend unavailable.'}</p>
    {value?.models!==null && value?.models!==undefined && <small>Required model readiness {value.models?'confirmed':'unavailable'}.</small>}
    {lastReady && <p><small>Last successful check <time dateTime={lastReady}>{new Date(lastReady).toLocaleString()}</time></small></p>}
  </div><button type="button" onClick={()=>setRefresh(value=>value+1)}>Refresh status</button></section>
}

function RouteLab({run}: {run:Trace}) {
  const [ms,setMs] = useState(120000)
  const [tokens,setTokens] = useState(256)
  const [allowStrong,setAllowStrong] = useState(true)
  const [requireVerification,setRequireVerification] = useState(false)
  const [allowRevision,setAllowRevision] = useState(true)
  const choice = run.routing.decision
  const rows = Object.entries(choice.candidates)
  return <section className="panel stack" id="route-lab"><h2>Routing and budget laboratory</h2>
    <p>Recorded policy <strong>{run.routing.policy ?? 'Unavailable'}</strong> selected <strong>{choice.selected ?? 'Unavailable'}</strong>. {choice.explanation}</p>
    {rows.length ? <>
      <p>Screen the recorded candidate estimates against different limits. These filters do not run the model or predict a new outcome.</p>
      <div className="form-grid">
        <label>Latency ceiling (ms)<input type="number" min={0} max={120000} value={ms} onChange={event=>setMs(Math.min(120000,Math.max(0,Number(event.target.value))))}/></label>
        <label>Output token ceiling<input type="number" min={0} max={512} value={tokens} onChange={event=>setTokens(Math.min(512,Math.max(0,Number(event.target.value))))}/></label>
        <label className="check"><input type="checkbox" checked={allowStrong} onChange={event=>setAllowStrong(event.target.checked)}/> Allow Qwen 7B</label>
        <label className="check"><input type="checkbox" checked={requireVerification} onChange={event=>setRequireVerification(event.target.checked)}/> Require verification</label>
        <label className="check"><input type="checkbox" checked={allowRevision} onChange={event=>setAllowRevision(event.target.checked)}/> Allow recorded revisions</label>
      </div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Candidate routing estimates"><table>
        <thead><tr>{['Candidate','Predicted correctness','Predicted latency','Recorded utility','Compute proxy','Constraint check','Recorded reasons'].map(label=><th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{rows.map(([id,row])=>{
          const reasons = filterCandidate(id,row,{ms,tokens,allowStrong})
          if (requireVerification && !run.definition.verify_answer) reasons.push('Recorded graph did not enable verification')
          if (!allowRevision && run.events.some(event=>event.kind==='graph.revised')) reasons.push('Recorded graph used a revision')
          return <tr key={id}><th scope="row">{id}</th><td>{row.correctness==null?'Unavailable':(row.correctness*100).toFixed(1)+'%'}</td>
            <td>{row.latency==null?'Unavailable':row.latency.toFixed(1)+' ms'}</td><td>{row.utility?.toFixed(3) ?? 'Unavailable'}</td>
            <td>{row.compute?.toFixed(2) ?? 'Unavailable'}</td><td>{reasons.join('; ') || 'Passes this screen'}</td><td>{row.reason_codes?.join(', ') || 'Unavailable'}</td></tr>
        })}</tbody>
      </table></div></> : <Empty>This recorded graph has no candidate ranking.</Empty>}
    <p>Candidate correctness estimates do not establish answer confidence. Calibrated answer confidence is unavailable.</p>
  </section>
}

export function RecordedStudio({runs,checksum}: {runs:Trace[];checksum:string}) {
  const [slug,setSlug] = useState(runs[0].slug)
  const [cursor,setCursor] = useState(0)
  const [playing,setPlaying] = useState(false)
  const run = runs.find(item=>item.slug===slug)!
  const {definition,states,visible} = stateAt(run,cursor)
  const current = visible.at(-1)
  const length = run.events.length
  useEffect(()=>{
    if (!playing || cursor>=length) return
    const timer = setTimeout(()=>setCursor(value=>Math.min(length,value+1)),650)
    return ()=>clearTimeout(timer)
  },[playing,cursor,length])
  const select = (id:string) => {setPlaying(false);setCursor(0);setSlug(id)}
  const step = (position:number) => {setPlaying(false);setCursor(position)}
  const exportReport = () => {
    const blob = new Blob([JSON.stringify({mode:'recorded',source:'Phase 4 development comparison',source_sha256:checksum,...run},null,2)],{type:'application/json'})
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href=url
    link.download='neuroroute-recorded-'+run.slug+'.json'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <>
    <AvailabilityPanel/>
    <section className="panel stack" id="guided-demo"><h2>Guided Demo</h2><ul className="evidence-list guided-requirements">{demo.map(([id,title,description,target])=><li key={id}>
      <strong>{id} · {title}</strong><span>{description}</span>
      {target ? <a href="#recorded-execution" onClick={()=>select(target)}>Open example</a> : <Link href="/evaluation">Open benchmark arena</Link>}
    </li>)}</ul><Link href="/requirements">View implementation and evidence for all six requirements</Link></section>
    <section className="panel stack recorded-canvas" id="recorded-execution">
      <div className="row"><div><div className="eyebrow">Recorded development run</div><h2>{run.title}</h2></div>
        <label>Example task<select value={slug} onChange={event=>select(event.target.value)}>{runs.map(item=><option value={item.slug} key={item.slug}>{item.title} · {item.category} · {item.difficulty}</option>)}</select></label></div>
      <p>{run.task}</p>
      <div className="actions replay-controls">
        <button type="button" disabled={cursor===0} onClick={()=>step(cursor-1)}><ArrowLeft size={16}/> Back</button>
        <button type="button" className="primary" onClick={()=>{if(cursor===length){setCursor(0);setPlaying(true)}else setPlaying(!playing)}}>{playing && cursor<length ? <><Pause size={16}/> Pause</> : <><Play size={16}/> Play</>}</button>
        <button type="button" disabled={cursor===length} onClick={()=>step(cursor+1)}>Step <ArrowRight size={16}/></button>
        <button type="button" onClick={exportReport}><Download size={16}/> Download report</button>
      </div>
      <label>Journal position · {cursor}/{length}<input type="range" value={cursor} min={0} max={length} onChange={event=>step(Number(event.target.value))}/></label>
      <div className="actions"><Label value={'revision '+definition.revision}/><span role="status">{current?.kind ?? 'Before first event'}</span></div>
      <div className="actions revisions" aria-label="Recorded graph revisions"><button type="button" onClick={()=>step(0)}>Initial graph</button>
        {run.events.flatMap((event,index)=>event.kind==='graph.revised' ? [<button type="button" key={event.sequence} onClick={()=>step(index+1)}>Revision {run.events.slice(0,index+1).filter(row=>row.kind==='graph.revised').length}</button>] : [])}</div>
      <Diagram definition={definition} states={states}/>
      <div className="split">
        <section className="panel stack"><h3>Recorded journal</h3>{visible.length ? <ol className="event-list replay-events">{visible.slice(-8).map((event,index)=><li key={event.sequence}>
          <button type="button" onClick={()=>step(Math.max(0,cursor-8)+index+1)}>{event.sequence} · {event.kind}</button> {event.node_id && <code>{event.node_id}</code>}
        </li>)}</ol> : <Empty>Play or step to inspect recorded events.</Empty>}</section>
        <section className="panel stack"><h3>Outcome and verification</h3>
          {cursor===length && <><Label value={run.status}/><p>Recorded client wall time {(run.client_wall_ms/1000).toFixed(2)} s.</p></>}
          {current && <Details title="Selected event output, reasons and measurements" value={current.payload}/>}
          {visible.filter(event=>event.kind==='verification.completed' || event.kind==='escalation.requested').map(event=><Details key={event.sequence} title={event.kind+' · event '+event.sequence} value={event.payload}/>)}
          {cursor<length && <p>The final outcome appears at the end of the journal.</p>}
        </section>
      </div>
      <Measurements events={visible}/>
    </section>
    <RouteLab key={slug} run={run}/>
  </>
}
