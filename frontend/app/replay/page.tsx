import Link from 'next/link'
import { Brand } from '@/components/brand'
import { RecordedStudio } from '@/components/recorded-studio'
import traces, { recordedSourceSha256 } from '@/lib/recorded-traces'
import { trace } from '@/lib/recorded-studio'

export const metadata = { title:'Execution Archive | NeuroRoute', description:'Explore preserved historical NeuroRoute execution journals.' }

export default function ReplayPage() {
  return <main className="landing evaluation-public">
    <header className="public-nav"><Brand/><nav aria-label="Public navigation"><Link href="/">Assistant</Link><Link href="/evaluation">Evaluation</Link><Link className="button" href="/login">Operator workspace</Link></nav></header>
    <div className="wrap evaluation-page stack">
      <header className="stack evaluation-header"><div className="eyebrow">Historical Execution Archive · Recorded Phase 4 Runs</div>
        <h1>Replay historical computational decisions.</h1>
        <p>Step through preserved Phase 4 development runs. These historical traces are recorded offline and kept separate from the live NeuroRoute Assistant.</p>
      </header>
      <RecordedStudio runs={traces.map(row=>trace.parse(row))} checksum={recordedSourceSha256}/>
    </div>
  </main>
}
