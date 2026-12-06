'use client'
import { useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import dynamic from 'next/dynamic'
import { Braces, GitBranch, Play, SlidersHorizontal } from 'lucide-react'
import { api, post } from '@/lib/client'
import { accepted, budget, evidence, graph, policies, runAccepted, type Graph } from '@/lib/contracts'
import { examples, type Example } from '@/lib/examples'
import { studioUrl } from '@/lib/navigation'
import { Failure, Loading } from './ui'
const Diagram = dynamic(() => import('./diagram'), {ssr:false,loading:Loading})

export function Playground() {
  const router = useRouter()
  const [example, setExample] = useState<Example | undefined>()
  const [formVersion, setFormVersion] = useState(0)
  const [mode, setMode] = useState('capability')
  const [preview, setPreview] = useState<Graph>()
  const [pending, setPending] = useState('')
  const [error, setError] = useState<unknown>()
  const lock = useRef(false)
  const submission = useRef<{fingerprint:string; key:string} | null>(null)
  const policy = useQuery({queryKey:['policies'],queryFn:({signal})=>api('routing/policies',policies,{signal})})
  const documents = useQuery({queryKey:['evidence',0],queryFn:({signal})=>api('evidence',evidence,{signal})})
  const learned = policy.data?.some((item)=>item.mode === 'learned' && item.authorized && item.available)
  const explicit = mode.startsWith('fixed-')
  return <div className="playground-workbench"><section className="panel stack task-composer">
    <div className="workbench-title"><Braces size={19}/><div><h2>Task composer</h2><p>Choose an example or define a task and its execution budget.</p></div></div>
    <label>Illustrative example<select defaultValue="" onChange={(event)=>{
      const next = examples[Number(event.target.value) - 1]
      setExample(next); setMode(next?.mode ?? 'capability'); setFormVersion((value)=>value+1); setPreview(undefined)
    }}><option value="">Custom task</option>{examples.map(({name}, index)=><option key={name} value={index+1}>{name}</option>)}</select></label>
    <form key={formVersion} onSubmit={async (event)=>{
      event.preventDefault()
      if (lock.current) return
      const action = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') ?? 'execute'
      const fields = new FormData(event.currentTarget)
      lock.current = true
      setPending(action); setError(undefined); setPreview(undefined)
      try {
        const limits = budget.parse({deadline_seconds:Number(fields.get('deadline')),max_output_tokens:Number(fields.get('tokens')),max_attempts:explicit ? 1 : Number(fields.get('attempts'))})
        const text = String(fields.get('task')).trim()
        if (!text) throw new Error('Enter a task.')
        const bounds = {deadline_seconds:limits.deadline_seconds,max_output_tokens:limits.max_output_tokens}
        const calculations = ['expression','second'].map((field)=>String(fields.get(field) ?? '').trim()).filter(Boolean).map((expression)=>({operation:String(fields.get('operation')),expression}))
        const verify = fields.has('verify')
        const document = String(fields.get('document') ?? '')
        const explain = fields.has('explain')
        const structured = String(fields.get('fields') ?? '').split(',').map((item)=>item.trim()).filter(Boolean)
        const reserve = Number(fields.get('reserve') ?? 0)
        const retrieval = Number(fields.get('retrieval') ?? 0)
        if (explicit && limits.max_output_tokens > 256) throw new Error('Fixed models support up to 256 output tokens.')
        if (!explicit && ((document && calculations.length) || (explain && calculations.length !== 1))) throw new Error('Evidence requires a document-only task. An assisted explanation requires one expression.')
        if (structured.length > 8 || structured.some((item)=>!/^[A-Za-z_][\w-]{0,31}$/.test(item)) || new Set(structured).size !== structured.length) throw new Error('Enter up to eight distinct JSON field names.')
        if (structured.length && (!verify || document || calculations.length)) throw new Error('JSON field checks require a verified text-only task.')
        if ((reserve && (!structured.length || retrieval || reserve >= bounds.max_output_tokens)) || (retrieval && (!document || !verify || retrieval >= bounds.max_output_tokens))) throw new Error('Retry tokens must fit the total budget. Use a verified document for retrieval or required JSON fields for a larger-model retry.')
        const request = explicit ? {component:mode === 'fixed-fast' ? 'qwen-fast' : 'qwen-strong',input:{text},budget:bounds}
          : {text,routing_mode:mode,budget:bounds,max_attempts:limits.max_attempts,calculations,explain,verify_answer:verify,document_id:document || null,
            required_json_fields:structured,escalation_output_tokens:reserve,retrieval_output_tokens:retrieval,generate_arithmetic_candidate:fields.has('speculative')}
        if (action === 'compile') {
          setPreview(await api('graphs/compile',graph,post(request)))
          return
        }
        const fingerprint = JSON.stringify(request)
        if (submission.current?.fingerprint !== fingerprint) submission.current = {fingerprint,key:crypto.randomUUID()}
        const key = submission.current.key
        if (explicit) {
          const run = await api('runs',runAccepted,post(request,key))
          router.push('/studio/playground?run=' + run.run_id)
        } else {
          const result = await api('graphs/execute',accepted,post(request,key))
          router.push(studioUrl('graph',result.graph_id))
        }
        submission.current = null
      } catch (failure) { setError(failure) }
      finally { lock.current = false; setPending('') }
    }}>
      <label>Task<textarea name="task" rows={6} maxLength={768} required defaultValue={example?.text} placeholder="Describe the computation, question, or evidence request."/></label>
      <div className="composer-settings stack">
      <h3><SlidersHorizontal size={16}/> Execution settings</h3>
      <label>Execution policy<select value={mode} onChange={(event)=>setMode(event.target.value)}><option value="capability">Capability routing · graph</option><option value="fixed-fast">Fixed Qwen 1.5B · direct run</option><option value="fixed-strong">Fixed Qwen 7B · direct run</option>{learned && <option value="learned">Learned routing · authorized graph</option>}</select></label>
      <div className="form-grid"><label>Deadline (seconds)<input type="number" name="deadline" min="0.1" max="120" step="0.1" defaultValue={example?.deadline ?? 90} required/></label>
      <label>Output token cap<input type="number" name="tokens" min="1" max={explicit ? 256 : 512} defaultValue={example?.tokens ?? 256} required/></label>
      {!explicit && <label>Maximum attempts<input type="number" name="attempts" min="1" max="12" defaultValue="12" required/></label>}</div>
      {!explicit && <><label className="check"><input name="verify" type="checkbox" defaultChecked={example?.verify}/> Verify answer</label>
      <details open={example?.expression ? true : undefined}><summary>Symbolic computation</summary><div className="form-grid">
        <label>Operation<select name="operation">{['arithmetic','simplify','solve','differentiate','integrate'].map((value)=><option key={value}>{value}</option>)}</select></label>
        <label>Expression<input name="expression" maxLength={160} defaultValue={example?.expression}/></label>
        <label>Second expression<input name="second" maxLength={160} defaultValue={example?.second}/></label>
        </div><label className="check"><input name="explain" type="checkbox" defaultChecked={example?.explain}/> Generate an explanation</label>
        <label className="check"><input name="speculative" type="checkbox" defaultChecked={example?.speculative}/> Generate arithmetic candidate before exact check</label></details>
      <details><summary>Evidence and retry budgets</summary>
        <label>Workspace evidence<select name="document"><option value="">Without evidence</option>{documents.data?.map((item)=><option key={item.id} value={item.id}>{item.source}</option>)}</select></label>
        {documents.error && <Failure error={documents.error}/>}
        <label>Required JSON fields (comma-separated)<input name="fields"/></label>
        <div className="form-grid"><label>Retrieval retry tokens<input name="retrieval" type="number" min="0" max="255" defaultValue="0"/></label><label>Larger-model retry tokens<input name="reserve" type="number" min="0" max="255" defaultValue="0"/></label></div>
      </details></>}
      </div>
      {error != null && <Failure error={error}/>}
      <div className="actions composer-actions">{!explicit && <button value="compile" disabled={Boolean(pending)}><GitBranch size={16}/> Compile graph</button>}<button className="primary" value="execute" disabled={Boolean(pending)}><Play size={16}/>{pending ? 'Submitting…' : 'Execute'}</button></div>
    </form>
  </section><section className="panel stack preview-workbench"><div className="workbench-title"><GitBranch size={19}/><div><h2>Compilation preview</h2><p>Selected components and dependencies before execution.</p></div></div>
    {preview ? <><div className="actions">{[...new Set(preview.nodes.flatMap(node=>node.component ? [node.component] : []))].map(component=><span className="badge" key={component}>{component}</span>)}</div><Diagram definition={preview} states={new Map()}/></>
      : <div className="preview-empty"><GitBranch size={33}/><p>{explicit ? 'Direct runs use a fixed component and return run telemetry.' : 'Compile to inspect the graph selected by the backend before dispatch.'}</p></div>}
    <ol className="workbench-steps"><li><strong>Compose</strong><span>Define task and constraints.</span></li><li><strong>Dispatch</strong><span>Watch node events in Graph Studio.</span></li><li><strong>Inspect</strong><span>Read the final output, verification and measured attempts.</span></li></ol>
  </section></div>
}
