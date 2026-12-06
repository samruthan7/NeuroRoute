import { SubpageHeader } from '@/components/assistant/SubpageHeader'
import { RecordedStudio } from '@/components/recorded-studio'
import traces, { recordedSourceSha256 } from '@/lib/recorded-traces'
import { trace } from '@/lib/recorded-studio'

export const metadata = {
  title: 'Execution Archive | NeuroRoute',
  description: 'Historical Phase 4 recorded execution explorer.',
}

export default function ArchivePage() {
  return (
    <div className="nr-app">
      <SubpageHeader />
      <main className="nr-subpage">
        <header>
          <div className="eyebrow">Historical Execution Archive · Recorded Phase 4 Traces</div>
          <h1 style={{ fontSize: '1.85rem', marginTop: '0.25rem' }}>
            Historical Execution Explorer
          </h1>
          <p style={{ color: 'var(--nr-muted)', fontSize: '0.92rem' }}>
            These are preserved historical Phase 4 development traces from local Qwen 1.5B/7B runs
            and are explicitly labeled as recorded archival artifacts, separate from live assistant
            inference.
          </p>
        </header>
        <RecordedStudio
          runs={traces.map((row) => trace.parse(row))}
          checksum={recordedSourceSha256}
        />
      </main>
    </div>
  )
}
