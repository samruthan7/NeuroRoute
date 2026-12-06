import Link from 'next/link'
import { Brand } from '@/components/brand'

const requirements = [
  ['R1','Computational components','Qwen 1.5B and 7B generate, SymPy calculates, MiniLM retrieves, and CPU DeBERTa NLI checks evidence.', 'backend/app/adapters', 'Recorded graph and measured attempts'],
  ['R2','Dynamic routing','Capability stays the default. The trained estimator supplies recorded candidate scores and budget feasibility.', 'backend/app/routing', 'Capability and learned traces with budget screening'],
  ['R3','Confidence estimation','Exact checks and evidence findings inform acceptance, inconclusive outcomes and abstention. Calibrated answer confidence is unavailable.', 'backend/app/execution', 'Symbolic verification and learned abstention'],
  ['R4','Cost and latency','Inspect observed load, generation, tokens and verification time. Monetary and energy measures are unavailable.', 'backend/app/execution/graph_executor.py', 'Recorded attempt timings and benchmark utilization'],
  ['R5','Escalation','Review symbolic correction, the larger-model retry and additional retrieval in the original event order.', 'backend/app/execution/graph_executor.py', 'Three captured graph revisions'],
  ['R6','Measurable improvement','The held-out comparison preserves uncertainty and the verified pipeline’s adverse result. R6 performance acceptance remains open.', 'docs/PHASE_5A_REPORT.md', 'All five frozen policy outcomes'],
] as const

export const metadata = {title:'Technical evaluation | NeuroRoute'}
export default function RequirementsPage() {
  return <main className="landing evaluation-public">
    <header className="public-nav"><Brand/><Link className="button primary" href="/">Open Assistant</Link></header>
    <div className="wrap evaluation-page stack"><div className="stack evaluation-header"><div className="eyebrow">SpectoV AI Track · SNH-AI-02</div><h1>Technical evaluation</h1><p>Implementation, live assistant behavior, and preserved benchmark evidence for the six compulsory requirements.</p></div>
      <div className="requirement-grid">{requirements.map(([id,title,description,path,evidence])=><article key={id}>
        <h2>{id} · {title}</h2><p>{description}</p><Link href={id==='R6'?'/evaluation':'/archive#guided-demo'}>{evidence}</Link>
        <a href={'https://github.com/samruthan7/NeuroRoute/tree/main/'+path}>Implementation reference ({path})</a>
      </article>)}</div>
    </div>
  </main>
}
