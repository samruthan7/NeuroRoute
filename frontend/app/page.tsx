import Link from 'next/link'
import { ArrowUpRight } from 'lucide-react'
import { AssistantWorkspace } from '@/components/assistant/AssistantWorkspace'
import recorded from '../../artifacts/phase5a/results-v1/summary.json'

export default function HomePage() {
  const capability = recorded.policies.C
  const baseline = recorded.policies.B
  const reduction = (100 * recorded.comparisons.C_vs_B.effects.latency_reduction).toFixed(1)

  const belowFold = (
    <section className="nr-about-band" id="architecture">
      <div className="nr-about-inner">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '1rem' }}>
          <div>
            <div className="eyebrow">Architecture &amp; Evidence · SNH-AI-02</div>
            <h2 style={{ marginTop: '0.3rem' }}>Adaptive Inference Orchestration</h2>
          </div>
          <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap' }}>
            <Link href="/evaluation" className="button">
              Technical Evaluation <ArrowUpRight size={15} />
            </Link>
            <Link href="/archive" className="button">
              Execution Archive
            </Link>
          </div>
        </div>

        <div className="nr-about-grid">
          <article className="nr-about-card">
            <h3>Multi-Tier Model &amp; Tool Routing</h3>
            <p>
              Combines Tier 0 deterministic CPU tools (SymPy, calculator, unit conversion,
              structured data) with Tier 1 fast and Tier 2 strong inference models, plus Tier 3
              vision, audio transcription, and pgvector retrieval.
            </p>
          </article>
          <article className="nr-about-card">
            <h3>Trained ML Routing Estimators</h3>
            <p>
              Integrates checksum-verified Phase 2B/2C gradient-boosting correctness and latency
              estimators alongside live capability policies, distinguishing model-specific
              predictions from general structural routing features.
            </p>
          </article>
          <article className="nr-about-card">
            <h3>Dynamic DAG &amp; Verification</h3>
            <p>
              Compiles an inspectable directed acyclic graph per turn with parallel independent
              branches, exact math/JSON/citation/NLI verification, bounded automatic escalation,
              and explicit termination reasons.
            </p>
          </article>
          <article className="nr-about-card">
            <h3>Preserved Phase 5A Benchmark</h3>
            <p>
              Original held-out evaluation (30 tasks/policy): Capability routing scored{' '}
              {capability.overall_correct}/{capability.submitted} ({reduction}% lower mean latency
              vs fixed Qwen 7B {baseline.overall_correct}/{baseline.submitted}, 0 strong calls). R6
              statistical superiority remains open.
            </p>
          </article>
        </div>

        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '0.75rem',
            fontSize: '0.8rem',
            color: 'var(--nr-muted)',
            borderTop: '1px solid var(--nr-border)',
            paddingTop: '1rem',
          }}
        >
          <span>
            Privacy: Isolated guest sessions enforced by PostgreSQL row-level security. User
            conversations and uploaded documents may contain personal information and are stored in
            your isolated session; uploaded documents are treated as untrusted data.
          </span>
          <a href="https://github.com/samruthan7/NeuroRoute">Open-source repository</a>
        </div>
      </div>
    </section>
  )

  return <AssistantWorkspace belowFold={belowFold} />
}
