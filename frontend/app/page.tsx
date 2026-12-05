import Link from 'next/link'
import { ArrowUpRight, Cpu, GitBranch, ShieldCheck, Sigma } from 'lucide-react'
import { Brand } from '@/components/brand'
export default function Landing() {
  return <main className="landing">
    <header className="public-nav"><Brand/><nav aria-label="Public navigation"><a href="#architecture">Architecture</a><a href="#evaluation">Evaluation</a><Link className="button primary" href="/studio">Launch Studio <ArrowUpRight size={16}/></Link></nav></header>
    <section className="hero wrap"><div><div className="eyebrow"><span className="dot"/> SpectoV 2026 · AI Track</div>
      <h1>Adaptive inference.<br/><em>Visible decisions.</em></h1>
      <p>NeuroRoute chooses computational components under a task budget and builds an inspectable execution graph. When verification finds a problem, the engine can revise the graph or withhold the answer.</p>
      <div className="actions"><Link className="button primary" href="/studio">Launch Studio <ArrowUpRight size={18}/></Link><a className="button" href="#evaluation">See evaluation</a></div>
    </div><div className="hero-diagram" aria-label="Illustrative architecture diagram">
      <div className="diagram-title"><GitBranch size={18}/> Adaptive execution <span>Architecture</span></div>
      <div className="diagram-node">Task + budget</div><div className="diagram-line"/>
      <div className="diagram-node selected">Capability router</div><div className="diagram-line"/>
      <div className="diagram-branches"><div>SymPy</div><div>Qwen</div><div>MiniLM</div></div><div className="diagram-line"/>
      <div className="diagram-node">Verification and bounded escalation</div>
    </div></section>
    <section id="architecture" className="wrap public-section"><div className="eyebrow">Architecture</div><h2>A computational path for each task</h2><p>A fixed pipeline assigns every task to the same model. NeuroRoute uses capabilities, resource observations and budget feasibility to select components and connect their typed inputs and outputs.</p>
      <div className="component-grid">
        <article className="panel"><Sigma/><h3>Symbolic computation</h3><p>SymPy performs bounded arithmetic and algebra operations.</p></article>
        <article className="panel"><Cpu/><h3>Local inference</h3><p>Qwen 1.5B and 7B generate text. MiniLM embeds queries and workspace evidence for retrieval.</p></article>
        <article className="panel"><ShieldCheck/><h3>Verification and escalation</h3><p>Exact checks, structure and citation evidence inform acceptance, a bounded revision, or abstention.</p></article>
      </div>
    </section>
    <section id="evaluation" className="wrap public-section"><div className="eyebrow">Phase 5A · 30 held-out tasks per policy</div><h2>Observed gains and limits</h2>
      <div className="component-grid"><article className="panel"><strong>19/30</strong><h3>Capability routing</h3><p>11.18 s observed mean latency and zero Qwen 7B calls.</p></article><article className="panel"><strong>18/30</strong><h3>Fixed Qwen 7B</h3><p>12.88 s observed mean latency.</p></article><article className="panel"><strong>5/30</strong><h3>Capability with verification</h3><p>Five correct answers and 25 abstentions.</p></article></div>
      <p>Statistical superiority was not established. The complete verified system missed the original joint performance target. R6 performance acceptance remains open.</p>
      <p>Five accepted correct answers describe a small subset of tasks. The evaluation used six task families and one laptop, which limits generalization.</p>
    </section>
    <footer className="wrap public-footer"><Brand/><span>Adaptive inference orchestration · SNH-AI-02</span></footer>
  </main>
}
