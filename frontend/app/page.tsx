import Link from 'next/link'
import { Activity, ArrowDownRight, ArrowRight, ArrowUpRight, Braces, ChartNoAxesCombined, Cpu, GitBranch, Layers3, ShieldCheck, Workflow } from 'lucide-react'
import { Brand } from '@/components/brand'
import recorded from '../../artifacts/phase5a/results-v1/summary.json'

const requirements = [
  {title:'Computational components', icon:Cpu, text:'Two Qwen 2.5 sizes, bounded SymPy, MiniLM retrieval and a CPU NLI verifier.'},
  {title:'Dynamic routing', icon:Workflow, text:'Choose a typed graph from task capabilities, provider residency and a resource budget. Compare the authorized learned policy.'},
  {title:'Verification and uncertainty', icon:ShieldCheck, text:'Inspect exact, structural, citation and NLI findings. Route scores estimate candidate success. Calibrated answer confidence is unavailable.'},
  {title:'Compute and latency', icon:Activity, text:'Separate model loading, generation, verification, token usage and host telemetry.'},
  {title:'Bounded escalation', icon:GitBranch, text:'Follow symbolic correction, larger-model retries and additional retrieval across graph revisions.'},
  {title:'Held-out evaluation', icon:ChartNoAxesCombined, text:'Compare five policies, with paired uncertainty and the original performance targets.'},
]

function RoutingIllustration() {
  return <figure className="route-figure" aria-label="Illustrative architecture diagram">
    <figcaption><span><Workflow size={17}/> Computational graph</span><span>Architecture illustration</span></figcaption>
    <div className="route-map">
      <div className="route-node route-input"><Braces size={18}/><span>Task + budget</span></div>
      <div className="route-wire"><i/></div>
      <div className="route-node route-router"><GitBranch size={18}/><span>Capability router</span></div>
      <div className="route-split"><i/><i/><i/></div>
      <div className="route-engines">
        <div className="route-node"><Braces size={16}/><span>SymPy</span><small>Exact computation</small></div>
        <div className="route-node"><Cpu size={16}/><span>Qwen</span><small>Local inference</small></div>
        <div className="route-node"><Layers3 size={16}/><span>MiniLM</span><small>Evidence retrieval</small></div>
      </div>
      <div className="route-split route-merge"><i/><i/><i/></div>
      <div className="route-node route-result"><ShieldCheck size={17}/><span>Verify or revise</span></div>
    </div>
    <div className="route-caption"><span>Typed inputs</span><ArrowRight size={14}/><span>Measured execution</span><ArrowRight size={14}/><span>Auditable outcome</span></div>
  </figure>
}

export default function Landing() {
  const capability = recorded.policies.C
  const baseline = recorded.policies.B
  const reduction = (100 * recorded.comparisons.C_vs_B.effects.latency_reduction).toFixed(1)
  return <main className="landing public-home">
    <header className="public-nav"><Brand/><nav aria-label="Public navigation"><a href="#architecture">Architecture</a><Link href="/evaluation">Evaluation</Link><Link className="button primary" href="/studio">Launch Studio <ArrowUpRight size={16}/></Link></nav></header>
    <section className="hero wrap">
      <div className="hero-copy">
        <div className="eyebrow"><span className="dot"/> Computational orchestration · SNH-AI-02</div>
        <h1>Adaptive inference.<br/><em>Visible decisions.</em></h1>
        <p>Route each task through models, retrieval and exact computation. Inspect what ran, why it was selected, and how verification changed the outcome.</p>
        <div className="actions"><Link className="button primary" href="/studio">Launch Studio <ArrowUpRight size={17}/></Link><Link className="button" href="/evaluation">Explore recorded results <ArrowRight size={16}/></Link></div>
      </div>
      <RoutingIllustration/>
    </section>
    <div className="architecture-strip"><div className="wrap">
      <span><GitBranch size={18}/> Typed execution graphs</span><span><ShieldCheck size={18}/> Bounded verification</span><span><Activity size={18}/> Replayable execution journal</span>
    </div></div>
    <section id="architecture" className="wrap public-section editorial-section">
      <header><div className="eyebrow">The architecture</div><h2>From a task to an auditable result.</h2><p>The router chooses feasible components. The compiler connects typed inputs and outputs. The journal records each attempt and any verification-driven revision.</p></header>
      <div className="requirement-grid">{requirements.map(({title,icon:Icon,text})=><article key={title}><Icon size={21}/><h3>{title}</h3><p>{text}</p></article>)}</div>
    </section>
    <section id="evaluation" className="public-section evidence-band"><div className="wrap editorial-section">
      <header><div className="eyebrow">Recorded Phase 5A · 30 held-out tasks per policy</div><h2>What the evaluation measured.</h2><p>Capability routing compared with fixed Qwen 7B. Statistical superiority was not established.</p></header>
      <div className="public-metrics">
        <div><span>Correct submissions</span><strong>{capability.overall_correct}/{capability.submitted}</strong><p>Fixed Qwen 7B scored {baseline.overall_correct}/{baseline.submitted}.</p></div>
        <div><span>Mean latency reduction</span><strong>{reduction}% <ArrowDownRight size={21}/></strong><p>{(capability.all_submission_latency_ms.mean/1000).toFixed(2)} s versus {(baseline.all_submission_latency_ms.mean/1000).toFixed(2)} s.</p></div>
        <div><span>Strong-model calls</span><strong>{capability.strong_calls}</strong><p>Fixed Qwen 7B dispatched {baseline.strong_calls}.</p></div>
      </div>
      <div className="evidence-footer"><p>The verified policies missed the original joint target. R6 performance acceptance remains open.</p><Link className="button evidence-link" href="/evaluation">View all five policies and intervals <ArrowUpRight size={16}/></Link></div>
    </div></section>
    <footer className="wrap public-footer"><Brand/><span>SpectoV 2026 · AI Track</span></footer>
  </main>
}
