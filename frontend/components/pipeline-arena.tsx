'use client'
import { useState } from 'react'

type Policy = {id:string; label:string; accuracy:number; coverage:number; latencyMs:number;
  abstained:number; strongCalls:number; inputTokens:number; outputTokens:number}

export function PipelineArena({policies}: {policies:Policy[]}) {
  const [reference,setReference] = useState('B')
  const [comparison,setComparison] = useState('C')
  const baseline = policies.find(row=>row.id===reference)!
  const selected = policies.find(row=>row.id===comparison)!
  const metrics = [
    ['Accuracy',(row:Policy)=>(row.accuracy*100).toFixed(1)+'%'],
    ['Answer coverage',(row:Policy)=>(row.coverage*100).toFixed(1)+'%'],
    ['Mean latency',(row:Policy)=>(row.latencyMs/1000).toFixed(2)+' s'],
    ['Abstentions',(row:Policy)=>row.abstained],
    ['Strong-model calls',(row:Policy)=>row.strongCalls],
    ['Observed input tokens',(row:Policy)=>row.inputTokens],
    ['Observed output tokens',(row:Policy)=>row.outputTokens],
  ] as const
  return <section className="panel stack" id="pipeline-arena">
    <h2>Pipeline comparison arena</h2>
    <p>Recorded Phase 5A results for 30 held-out tasks per policy. Token totals reflect available measurements.</p>
    <div className="split">
      <label>Reference policy<select value={reference} onChange={event=>setReference(event.target.value)}>
        {policies.map(row=><option value={row.id} key={row.id}>{row.id} · {row.label}</option>)}
      </select></label>
      <label>Comparison policy<select value={comparison} onChange={event=>setComparison(event.target.value)}>
        {policies.map(row=><option value={row.id} key={row.id}>{row.id} · {row.label}</option>)}
      </select></label>
    </div>
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Selected pipeline comparison">
      <table><thead><tr><th scope="col">Metric</th><th scope="col">Policy {baseline.id}</th><th scope="col">Policy {selected.id}</th></tr></thead>
        <tbody>{metrics.map(([label,value])=><tr key={label}><th scope="row">{label}</th><td>{value(baseline)}</td><td>{value(selected)}</td></tr>)}</tbody>
      </table>
    </div>
    <p>See the paired intervals below for the comparisons included in the frozen protocol.</p>
  </section>
}
