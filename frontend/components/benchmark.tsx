'use client'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { z } from 'zod'
import { ApiError,percent,seconds } from '@/lib/client'
import { benchmark,record } from '@/lib/contracts'
import { Details, Failure, Loading } from './ui'

const labels: Record<string,string> = {A:'Fixed Qwen 1.5B',B:'Fixed Qwen 7B',C:'Capability routing',D:'Capability with verification and escalation',E:'Learned with verification and escalation'}
const schema = z.object({publication:benchmark,supplemental:record.nullable()})
const archivedPolicy = z.object({
  submitted:z.number(), overall_correct:z.number(), strong_calls:z.number(),
  statuses:z.record(z.string(),z.number()),
  all_submission_latency_ms:z.object({mean:z.number().nullable(),median:z.number().nullable(),p95:z.number().nullable()}),
})
const recoverySchema = z.object({policies:z.record(z.string(),archivedPolicy),comparisons:record,resources:record})
const ablationLabels: Record<string,string> = {
  F:'Fixed 7B graph', G:'Verification without escalation', H:'Inline evidence without retrieval',
  I:'Generation without symbolic input', J:'Learned routing without residency input',
}
export default function BenchmarkLab() {
  const [metric,setMetric] = useState('accuracy')
  const [policy,setPolicy] = useState('C')
  const query = useQuery({queryKey:['benchmark'],queryFn:async ({signal})=>{
    const response = await fetch('/api/studio-benchmark',{signal})
    if (!response.ok) throw new ApiError(response.status)
    return schema.parse(await response.json())
  }})
  if (query.error) return <Failure error={query.error}/>
  if (!query.data) return <Loading/>
  const {publication,supplemental} = query.data
  const recovery = recoverySchema.safeParse(supplemental?.recovery).data
  const rows = Object.entries(publication.policies).filter(([key])=>key in labels)
  const selected = publication.policies[policy]
  const strongCalls = record.safeParse(supplemental?.strongCalls).data
  const chart = rows.map(([key,row])=>({key,value: metric==='accuracy' ? row.overall_accuracy*100 : metric==='coverage' ? row.answer_coverage*100 : row.all_submission_latency_ms.mean == null ? null : row.all_submission_latency_ms.mean/1000}))
  return <div className="stack"><section className="panel stack"><div className="row"><div><h2>Primary held-out experiment</h2>{supplemental && <p>30 tasks per policy · six task families</p>}</div>
    <label>Chart metric<select value={metric} onChange={(event)=>setMetric(event.target.value)}><option value="accuracy">Overall accuracy (%)</option><option value="coverage">Answer coverage (%)</option><option value="latency">Mean latency (s)</option></select></label></div>
    <div className="chart" aria-hidden="true"><ResponsiveContainer><BarChart data={chart}><CartesianGrid vertical={false} stroke="var(--line)"/><XAxis dataKey="key" stroke="var(--muted)"/><YAxis stroke="var(--muted)"/><Tooltip/><Bar dataKey="value" fill="#36aee8" radius={[4,4,0,0]} isAnimationActive={false}/></BarChart></ResponsiveContainer></div>
    <div className="table-scroll"><table><caption>Primary policy outcomes</caption><thead><tr>{['Policy','Correct','Incorrect answers','Abstained','Coverage','Selective accuracy','Mean','Median','P95','7B calls'].map((label)=><th key={label}>{label}</th>)}</tr></thead>
      <tbody>{rows.map(([key,row])=><tr key={key}><th scope="row">{key} · {labels[key]}</th><td>{row.overall_correct}/{row.submitted} ({percent(row.overall_accuracy)})</td><td>{row.statuses.completed === undefined ? 'Unavailable' : row.statuses.completed-row.overall_correct}</td><td>{row.statuses.abstained ?? 0}</td><td>{percent(row.answer_coverage)}</td><td>{percent(row.selective_accuracy)}</td><td>{seconds(row.all_submission_latency_ms.mean)}</td><td>{seconds(row.all_submission_latency_ms.median)}</td><td>{seconds(row.all_submission_latency_ms.p95)}</td><td>{String(strongCalls?.[key] ?? 'Unavailable')}</td></tr>)}</tbody></table></div>
    <p>Primary Pareto frontier {publication.pareto_policies.join(', ') || 'unavailable'}. {supplemental && 'The complete verified system missed the original joint target. R6 remains open. In the verified arms, five accepted correct answers came from a small arithmetic subset.'}</p>
  </section>
  <section className="panel stack"><h2>Policy breakdown</h2><label>Policy<select value={policy} onChange={(event)=>setPolicy(event.target.value)}>{rows.map(([key])=><option key={key} value={key}>{key} · {labels[key]}</option>)}</select></label>
    {selected && <><div className="table-scroll"><table><caption>Correct outcomes by cohort</caption><thead><tr><th>Dimension</th><th>Cohort</th><th>Correct</th></tr></thead><tbody>{(['category','difficulty'] as const).flatMap((dimension)=>Object.entries(selected[dimension]).map(([name,row])=><tr key={dimension+name}><td>{dimension}</td><th scope="row">{name.replaceAll('_',' ')}</th><td>{row.correct}/{row.submitted}</td></tr>))}</tbody></table></div>
    <Details title="Token counts, provider durations and computational proxies" value={selected.compute}/>
    <Details title="Verification acceptance and correct-candidate rejection" value={selected.verification}/>
    <Details title="Escalation effectiveness" value={selected.escalation}/></>}
  </section>
  <section className="panel stack"><h2>Paired effects and uncertainty</h2>{supplemental && <p>Primary intervals resample the six task families. Statistical superiority for C versus B was not established.</p>}
    {publication.comparisons.filter((item)=>item.challenger in labels && item.baseline in labels).map((item)=><Details key={item.challenger+item.baseline} title={item.challenger+' versus '+item.baseline+' · '+item.task_pairs+' pairs'} value={{effects:item.effects,intervals:item.confidence_intervals}}/>)}
    {supplemental && <Details title="Original hypotheses and threshold outcomes" value={supplemental.hypotheses}/>}
  </section>
  {supplemental && <section className="panel stack"><h2>Ablation experiments</h2><p>The original wave had infrastructure failures. The separate recovery wave completed 85 submissions using the same tasks. Cross-wave contrasts use historical references.</p>
    <Details title="Original wave terminal accounting" value={supplemental.incident}/>
    {recovery && <><div className="table-scroll"><table><caption>Recovered wave outcomes</caption>
      <thead><tr>{['Policy','Correct','Completed','Abstained','Mean','Median','P95','7B calls'].map((field)=><th key={field}>{field}</th>)}</tr></thead>
      <tbody>{Object.entries(recovery.policies).map(([key,row])=><tr key={key}><th scope="row">{key} · {ablationLabels[key]}</th>
        <td>{row.overall_correct}/{row.submitted}</td><td>{row.statuses.completed ?? 0}</td><td>{row.statuses.abstained ?? 0}</td>
        <td>{seconds(row.all_submission_latency_ms.mean)}</td><td>{seconds(row.all_submission_latency_ms.median)}</td>
        <td>{seconds(row.all_submission_latency_ms.p95)}</td><td>{row.strong_calls}</td></tr>)}</tbody>
    </table></div><Details title="Recovered wave paired comparisons and historical references" value={recovery.comparisons}/></>}
    <h2>Historical resource measurements</h2><p>Phase 5A host-wide samples and provider residency cohorts. Energy, financial cost, and per-request GPU attribution are unavailable.</p>
    <Details title="Host resource samples" value={supplemental.resources}/><Details title="Model residency cohorts" value={supplemental.residency}/>
  </section>}
  <section className="panel stack"><h2>Publication provenance</h2><Details title="Dataset, rubric and checksums" value={publication.provenance}/><ul>{publication.limitations.map((item)=><li key={item}>{item}</li>)}</ul></section>
  </div>
}
