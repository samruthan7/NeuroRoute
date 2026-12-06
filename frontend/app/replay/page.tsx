import Link from 'next/link'
import { Brand } from '@/components/brand'
import { RecordedStudio } from '@/components/recorded-studio'
import traces, { recordedSourceSha256 } from '@/lib/recorded-traces'
import { trace } from '@/lib/recorded-studio'

export const metadata = { title:'Recorded Studio | NeuroRoute', description:'Explore real NeuroRoute execution journals without signing in.' }

export default function ReplayPage() {
  return <main className="landing evaluation-public">
    <header className="public-nav"><Brand/><nav aria-label="Public navigation"><Link href="/evaluation">Evaluation</Link><Link className="button" href="/login">Private workspace</Link></nav></header>
    <div className="wrap evaluation-page stack">
      <header className="stack evaluation-header"><div className="eyebrow">Public Studio · Recorded mode</div>
        <h1>Replay computational decisions.</h1>
        <p>Step through genuine development runs. Inspect routing estimates, node outputs, verification and escalation without using an inference server or a workspace token.</p>
      </header>
      <RecordedStudio runs={traces.map(row=>trace.parse(row))} checksum={recordedSourceSha256}/>
    </div>
  </main>
}
