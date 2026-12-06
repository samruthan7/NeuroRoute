'use client'
import { Suspense, useState } from 'react'
import Link from 'next/link'
import dynamic from 'next/dynamic'
import { useRouter, useSearchParams } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Database, FileText, Filter, History as HistoryIcon } from 'lucide-react'
import { z } from 'zod'
import { api, post } from '@/lib/client'
import { evidence, history, nliReadiness, policies, record, uuid } from '@/lib/contracts'
import { studioUrl } from '@/lib/navigation'
import { DirectRun, Execution } from './execution'
import { Playground } from './playground'
import { HostTelemetry, RetrievalInspector } from './studio-observations'
import { OverviewActivity } from './overview-activity'
import { Empty, Failure, Label, Loading } from './ui'
const Benchmark = dynamic(()=>import('./benchmark'),{ssr:false,loading:Loading})
const shared = ['graph','routing','verification','escalation','resources']
const descriptions: Record<string,string> = {
  overview:'Backend readiness, registered components and recent workspace activity.',
  playground:'Compile or execute a task using the registered computational components.',
  graph:'Inspect the computational DAG, node outcomes and persisted revisions.',
  routing:'Explore structured routing decisions and candidate estimates.',
  verification:'Review checks, evidence and the final acceptance decision.',
  escalation:'Follow verification-triggered revisions and budget decisions.',
  benchmark:'Compare the five policies and inspect the Phase 5A evidence.',
  resources:'Review measured execution telemetry and its availability.',
  history:'Browse persisted graph executions in this workspace.',
  evidence:'Ingest bounded text and select owner-scoped evidence for retrieval.',
  settings:'Manage your Studio session and display preference.',
}
function Selector({id,section}: {id?:string;section:string}) {
  const router = useRouter()
  const recent = useQuery({queryKey:['history',0,''],queryFn:({signal})=>api('graphs?limit=20',history,{signal})})
  return <form className="row panel" onSubmit={(event)=>{
    event.preventDefault()
    const value = String(new FormData(event.currentTarget).get('execution')).trim()
    router.push(studioUrl(section,value))
  }}>
    <label>Execution ID<input key={id} name="execution" list="recent-executions" defaultValue={id} required pattern="[a-fA-F0-9]{8}(-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}"/></label>
    <datalist id="recent-executions">{recent.data?.map((item)=><option key={item.id} value={item.id}>{item.family} · {item.status}</option>)}</datalist>
    <button className="primary">Inspect execution</button>
  </form>
}
function History({compact=false}: {compact?:boolean}) {
  const [offset,setOffset] = useState(0)
  const [filters,setFilters] = useState('')
  const [start,setStart] = useState('')
  const query = useQuery({queryKey:['history',offset,filters],queryFn:({signal})=>api('graphs?limit=21&offset='+offset+filters,history,{signal}),
    refetchOnMount:'always',refetchInterval:(query)=>query.state.data?.some((item)=>['queued','running'].includes(item.status)) ? 5000 : false})
  return <section className="panel stack history-panel"><h2 className="icon-heading"><HistoryIcon size={19}/>{compact?'Recent executions':'Persisted graph executions'}</h2>
  {!compact && <form className="history-filters" onReset={()=>{setFilters('');setStart('');setOffset(0)}} onSubmit={(event)=>{
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const params = new URLSearchParams()
    for (const key of ['status','policy','task']) {
      const value = String(fields.get(key) ?? '').trim()
      if (value) params.set(key,value)
    }
    const end = String(fields.get('end') ?? '')
    if (start) params.set('created_from',new Date(start+'T00:00:00').toISOString())
    if (end) {
      const nextDay = new Date(end+'T00:00:00')
      nextDay.setDate(nextDay.getDate()+1)
      params.set('created_before',nextDay.toISOString())
    }
    setFilters(params.size ? '&'+params : '')
    setOffset(0)
  }}>
    <label>Task search<input type="search" name="task" maxLength={120}/></label>
    <label>Status<select name="status"><option value="">All statuses</option>{['queued','running','completed','abstained','failed','timed_out','cancelled'].map(item=><option key={item}>{item}</option>)}</select></label>
    <label>Routing policy<select name="policy"><option value="">All policies</option>{['capability','learned','fixed-strong'].map(item=><option key={item}>{item}</option>)}</select></label>
    <label>From date<input type="date" name="start" value={start} onChange={event=>setStart(event.target.value)}/></label>
    <label>Through date<input type="date" name="end" min={start || undefined}/></label>
    <div className="actions"><button className="primary"><Filter size={15}/> Apply filters</button><button type="reset">Reset</button></div>
  </form>}
  {query.error ? <Failure error={query.error}/> : !query.data ? <Loading/> : query.data.length ? <div className="table-scroll"><table><thead><tr><th>Execution</th><th>Graph family</th><th>Status</th><th>Routing policy</th><th>Created</th></tr></thead><tbody>{query.data.slice(0,compact?5:20).map((item)=><tr key={item.id}><th scope="row"><Link href={studioUrl('graph',item.id)}>{item.id.slice(0,8)}</Link></th><td>{item.family}</td><td><Label value={item.status}/></td><td>{item.policy ?? 'Unavailable'}</td><td>{new Date(item.created_at).toLocaleString()}</td></tr>)}</tbody></table></div> : <Empty>No graph executions on this page. <Link href="/studio/playground">Open Playground</Link></Empty>}
  {!compact && <div className="actions"><button disabled={!offset} onClick={()=>setOffset(offset-20)}>Previous</button><span>Page {offset/20+1}</span><button disabled={query.data?.length!==21 || offset>=10000} onClick={()=>setOffset(offset+20)}>Next</button></div>}</section>
}
function Overview() {
  const ready = useQuery({queryKey:['readiness'],queryFn:async ({signal})=>{
    const response = await fetch('/api/studio/readyz',{signal})
    if (response.status === 503) {
      const result = await response.json()
      if (result.status === 'unready') return record.parse(result)
    }
    if (!response.ok) throw new Error('Readiness is unavailable.')
    return record.parse(await response.json())
  },refetchInterval:30000})
  const components = useQuery({queryKey:['components'],queryFn:({signal})=>api('components',z.object({components:z.array(record)}),{signal})})
  const routing = useQuery({queryKey:['policies'],queryFn:({signal})=>api('routing/policies',policies,{signal})})
  const models = useQuery({queryKey:['model-status'],queryFn:({signal})=>api('models/status',record,{signal})})
  const nli = useQuery({queryKey:['nli-readiness'],queryFn:({signal})=>api('system/nli',nliReadiness,{signal}),refetchInterval:30000})
  const nliLabels = {
    available:'Available · initialization unobserved', initialized:'Initialized in a prior worker',
    unavailable:'Unavailable', initialization_failure:'Initialization failure', execution_failure:'Execution failure',
  }
  return <div className="stack overview"><div className="fact-grid readiness-grid">{[['Backend readiness',ready.data?.status],['Database',ready.data?.database],['Required Ollama models',ready.data?.ollama_models],['Dispatcher',ready.data?.dispatcher]].map(([label,value])=><div className="panel" key={String(label)}><span>{String(label)}</span><strong><span className={'dot '+(value===true || value==='ready'?'online':'')}/>{value === true || value === 'ready' ? 'Ready' : value === false ? 'Unavailable' : String(value ?? 'Unknown')}</strong></div>)}</div>
    {ready.error && <Failure error={ready.error}/>}
    {ready.dataUpdatedAt>0 && <small>Readiness checked {new Date(ready.dataUpdatedAt).toLocaleTimeString()}</small>}
    <OverviewActivity/>
    <div className="split dashboard-split"><section className="panel stack"><h2>Component registry</h2>{components.error ? <Failure error={components.error}/> : !components.data ? <Loading/> : components.data.components.map((item,index)=><div className="row item" key={index}><div><strong>{String(item.id ?? item.component ?? item.model ?? 'Registered adapter')}</strong>{typeof item.capability==='string' && <small className="component-meta">{item.capability}{typeof item.model==='string' ? ' · '+item.model : ''}</small>}</div><span>{item.model_digest ? 'Installation observed' : item.model ? 'Installation unavailable' : 'Registered'}</span></div>)}
    <h3>Standalone CPU NLI verifier</h3>
    {nli.error ? <Failure error={nli.error}/> : !nli.data ? <Loading/> : <>
      <p>Registered · {nliLabels[nli.data.status]}</p>
      {nli.data.observed_at && <small>Last worker observation {new Date(nli.data.observed_at).toLocaleString()}</small>}
    </>}
    <small>Workers are short-lived. Numerical reliability is unset. Semantic acceptance is disabled.</small></section>
    <section className="panel stack"><h2>Routing policies</h2>{routing.error ? <Failure error={routing.error}/> : !routing.data ? <Loading/> : routing.data.map((item)=><div key={item.mode} className="row item"><strong>{item.mode}</strong><span>{item.default ? 'Default · ' : ''}{item.available && item.authorized ? 'Available' : 'Unavailable'}</span></div>)}
    <p>Learned predictor artifacts {models.data?.learned_available === true ? 'available' : 'unavailable or unknown'}.</p></section></div>
    <section className="panel stack"><h2>Inspect an execution</h2>
      <div className="overview-links">
        <Link href="/studio/graph"><strong>Graph</strong><span>Node states, dependencies and revisions</span></Link>
        <Link href="/studio/routing"><strong>Routing</strong><span>Candidate scores, budgets and model selection</span></Link>
        <Link href="/studio/verification"><strong>Verification</strong><span>Findings, acceptance and abstention</span></Link>
        <Link href="/studio/resources"><strong>Compute</strong><span>Latency, tokens and host resources</span></Link>
        <Link href="/studio/escalation"><strong>Escalation</strong><span>Retry reasons, revisions and final decisions</span></Link>
        <Link href="/evaluation"><strong>Recorded evaluation</strong><span>Five policies, uncertainty and the open R6 gate</span></Link>
      </div>
    </section>
    <div className="split dashboard-split"><History compact/><HostTelemetry/></div>
    <section className="panel callout-row"><div><h2>Workspace benchmark</h2><p>Owner-scoped compute, verification and ablation accounting.</p></div><Link className="button" href="/studio/benchmark">Open Benchmark Laboratory</Link></section></div>
}
function Evidence() {
  const cache = useQueryClient()
  const [offset,setOffset] = useState(0)
  const query = useQuery({queryKey:['evidence',offset],queryFn:({signal})=>api('evidence?offset='+offset,evidence,{signal})})
  const ingest = useMutation({mutationFn:(payload:{source:string;content:string})=>api('evidence',z.object({document_id:uuid,chunks:z.number()}),post(payload)),
    onSuccess:()=>cache.invalidateQueries({queryKey:['evidence']})})
  return <div className="split evidence-workbench"><section className="panel"><h2 className="icon-heading"><Database size={18}/> Ingest text</h2><form onSubmit={(event)=>{
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    ingest.mutate({source:String(fields.get('source')).trim(),content:String(fields.get('content')).trim()},{onSuccess:()=>form.reset()})
  }}><label>Source name<input required name="source" maxLength={256}/></label><label>Source text<textarea required name="content" maxLength={3072} rows={7}/></label><button className="primary" disabled={ingest.isPending}>{ingest.isPending?'Embedding…':'Ingest evidence'}</button></form>
  {ingest.error && <Failure error={ingest.error}/>}
  {ingest.data && <p role="status">Stored {ingest.data.chunks} chunks. Select this source in Playground.</p>}</section>
  <section className="panel stack"><h2 className="icon-heading"><FileText size={18}/> Workspace sources</h2>{query.error ? <Failure error={query.error}/> : !query.data ? <Loading/> : query.data.length ? <ul className="source-list">{query.data.map((item)=><li key={item.id}><FileText size={16}/><div><strong>{item.source}</strong><code>{item.id}</code></div></li>)}</ul> : <Empty>No evidence sources on this page.</Empty>}
  <div className="actions"><button disabled={!offset} onClick={()=>setOffset(offset-20)}>Previous</button><button disabled={query.data?.length!==20 || offset>=10000} onClick={()=>setOffset(offset+20)}>Next</button></div></section></div>
}
function Settings() {
  const logout = useMutation({mutationFn:async ()=>{
    const response = await fetch('/api/session',{method:'DELETE'})
    if (!response.ok) throw new Error('Sign-out failed.')
    location.replace('/login')
  }})
  return <section className="panel stack"><h2>Workspace session</h2><p>Sessions expire after one hour. The theme preference is stored in this browser and can be changed in the top bar.</p><button onClick={()=>logout.mutate()} disabled={logout.isPending}>Sign out</button>{logout.error && <Failure error={logout.error}/>}</section>
}
function SectionContent({section}: {section:string}) {
  const params = useSearchParams()
  const id = uuid.safeParse(params.get('execution')).data?.toLowerCase()
  const run = uuid.safeParse(params.get('run')).data?.toLowerCase()
  if (shared.includes(section)) return <div className="stack">{section==='resources' && <HostTelemetry/>}<Selector id={id} section={section}/>
    {id ? <Execution key={id} id={id} section={section}/> : <Empty>Select a graph execution to inspect. <Link href="/studio/history">Browse history</Link></Empty>}</div>
  if (section==='overview') return <Overview/>
  if (section==='playground') return <div className="stack"><Playground/>{run && <DirectRun key={run} id={run}/>}
    {id && <section className="stack"><h2>Selected execution</h2><Execution key={id} id={id} section="graph"/></section>}</div>
  if (section==='benchmark') return <Benchmark/>
  if (section==='history') return <History/>
  if (section==='evidence') return <div className="stack"><Evidence/>
    <Selector id={id} section={section}/>{id && <RetrievalInspector id={id}/>}</div>
  return <Settings/>
}
export function StudioSection({section,title}: {section:string;title:string}) {
  return <><header className="section-header"><div className="eyebrow">NeuroRoute Studio</div><h1>{title}</h1><p>{descriptions[section]}</p></header>
    <Suspense fallback={<Loading/>}><SectionContent section={section}/></Suspense></>
}
