import Link from 'next/link'
import { ArrowUpRight } from 'lucide-react'
import { Brand } from '@/components/brand'
import { PipelineArena } from '@/components/pipeline-arena'
import summary from '../../../artifacts/phase5a/results-v1/summary.json'

const labels = {
  A: 'Fixed Qwen 1.5B',
  B: 'Fixed Qwen 7B',
  C: 'Capability routing',
  D: 'Capability + verification and escalation',
  E: 'Learned + verification and escalation',
} as const
const percent = (fraction: number) => (100 * fraction).toFixed(1) + '%'
const seconds = (ms: number) => (ms / 1000).toFixed(2) + ' s'
const interval = (values: number[], scale: number) => values.map((value) => (value * scale).toFixed(1)).join(' to ')
const keys = Object.keys(labels) as (keyof typeof labels)[]

export const metadata = { title: 'Recorded evaluation | NeuroRoute' }

export default function Evaluation() {
  const comparisons = [
    ['A vs B', summary.comparisons.A_vs_B],
    ['C vs B', summary.comparisons.C_vs_B],
    ['D vs B', summary.comparisons.D_vs_B],
    ['E vs B', summary.comparisons.E_vs_B],
    ['E vs D', summary.comparisons.E_vs_D],
  ] as const
  return <main className="landing evaluation-public">
    <header className="public-nav"><Brand/><nav aria-label="Public navigation"><Link href="/">Assistant</Link><Link href="/history">History</Link><Link href="/analytics">Analytics</Link><Link href="/archive">Archive</Link><Link className="button primary" href="/">Open Assistant <ArrowUpRight size={16}/></Link></nav></header>
    <div className="wrap evaluation-page stack">
      <div className="stack evaluation-header">
        <div className="eyebrow">Recorded evidence · Frozen Phase 5A evaluation</div>
        <h1>Five policies, one held-out comparison</h1>
        <p>Each policy ran on the same 30 tasks across six families. The recorded results are available without a workspace session.</p>
      </div>
      <PipelineArena policies={keys.map(id=>{
        const row = summary.policies[id]
        return {id,label:labels[id],accuracy:row.overall_accuracy,coverage:row.answer_coverage,
          latencyMs:row.all_submission_latency_ms.mean,abstained:'abstained' in row.statuses?row.statuses.abstained:0,
          strongCalls:row.strong_calls,inputTokens:row.input_tokens.total,outputTokens:row.output_tokens.total}
      })}/>
      <section className="evaluation-figures" aria-label="Primary measurements">
        <figure className="panel"><figcaption><h2>Overall accuracy</h2><p>Correct answers among all submissions.</p></figcaption>
          <ul className="distribution">{keys.map(key=><li key={key}><span>{key} · {labels[key]}</span><strong>{percent(summary.policies[key].overall_accuracy)}</strong><progress aria-label={labels[key]} max={1} value={summary.policies[key].overall_accuracy}/></li>)}</ul>
        </figure>
        <figure className="panel"><figcaption><h2>Mean latency</h2><p>Observed end-to-end submission duration.</p></figcaption>
          <ul className="distribution">{keys.map(key=><li key={key}><span>{key} · {labels[key]}</span><strong>{seconds(summary.policies[key].all_submission_latency_ms.mean)}</strong><progress aria-label={labels[key]} max={Math.max(...keys.map(id=>summary.policies[id].all_submission_latency_ms.mean))} value={summary.policies[key].all_submission_latency_ms.mean}/></li>)}</ul>
        </figure>
      </section>
      <section className="panel stack">
        <h2>Primary policy outcomes</h2>
        <p id="primary-method">Accuracy includes all submissions. Latency covers all observed submissions.</p>
        <p className="mobile-scroll-note">Scroll the table horizontally for all metrics.</p>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Scrollable primary policy outcomes">
          <table aria-describedby="primary-method">
            <thead><tr>{['Policy','Correct','Coverage','Abstained','Mean','Median','P95','7B calls','Observed input tokens','Observed output tokens'].map((label)=><th key={label} scope="col">{label}</th>)}</tr></thead>
            <tbody>{keys.map((key) => {
              const policy = summary.policies[key]
              return <tr key={key}><th scope="row">{key} · {labels[key]}</th>
                <td>{policy.overall_correct}/{policy.submitted} ({percent(policy.overall_accuracy)})</td>
                <td>{percent(policy.answer_coverage)}</td><td>{'abstained' in policy.statuses ? policy.statuses.abstained : 0}</td>
                <td>{seconds(policy.all_submission_latency_ms.mean)}</td><td>{seconds(policy.all_submission_latency_ms.median)}</td>
                <td>{seconds(policy.all_submission_latency_ms.p95)}</td><td>{policy.strong_calls}</td>
                <td>{policy.input_tokens.total} ({policy.input_tokens.observed} measurements)</td>
                <td>{policy.output_tokens.total} ({policy.output_tokens.observed} measurements)</td></tr>
            })}</tbody>
          </table>
        </div>
      </section>
      <section className="panel stack">
        <h2>Paired effects and uncertainty</h2>
        <p>Capability routing observed a 3.3 percentage-point accuracy gain, 13.2% lower mean latency, and 100% fewer 7B invocations relative to fixed Qwen 7B. Statistical superiority was not established.</p>
        <p id="interval-method">95% intervals from resampling the six task families.</p>
        <p className="mobile-scroll-note">Scroll the table horizontally for all intervals.</p>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Scrollable paired uncertainty intervals">
          <table aria-describedby="interval-method">
            <thead><tr><th scope="col">Comparison</th><th scope="col">Paired tasks</th><th scope="col">Accuracy change (pp)</th><th scope="col">Latency reduction (%)</th></tr></thead>
            <tbody>{comparisons.map(([label, row]) => <tr key={label}><th scope="row">{label}</th><td>{row.task_pairs}</td>
              <td>{interval(row.group_bootstrap_95_percent.accuracy_difference, 100)}</td>
              <td>{interval(row.group_bootstrap_95_percent.latency_reduction, 100)}</td></tr>)}</tbody>
          </table>
        </div>
        <p>Each verified arm accepted five correct answers and abstained on 25 submissions. Both missed the original performance target. <strong>R6 performance acceptance remains open.</strong> The six task families and single-machine setting limit generalization.</p>
      </section>
      <section className="panel stack">
        <h2>Recorded development revisions</h2>
        <p>Phase 4 controller trials exercised actual computation on development inputs. The cases below describe captured outcomes, with one automatic revision allowed per execution.</p>
        <ul className="evidence-list">
          <li><strong>Symbolic correction</strong><span>An unverified arithmetic candidate triggered an exact SymPy calculation. The paired development panel recorded one newly accepted correct answer from this correction in each verified policy.</span></li>
          <li><strong>Small-to-large retry</strong><span>After 16 output tokens, Qwen 1.5B returned truncated JSON. Revision 1 retained analysis and prompt and dispatched Qwen 7B. Its 42-token result passed the required structure check. Meaning remained unverified.</span></li>
          <li><strong>Evidence retrieval retry</strong><span>Missing answer support triggered a second MiniLM embedding and a search for a different excerpt in the same document. The revised answer received an NLI entailment signal and the controller abstained.</span></li>
        </ul>
        <Link href="/studio/playground">Open authenticated Playground for live execution</Link>
      </section>
    </div>
  </main>
}
