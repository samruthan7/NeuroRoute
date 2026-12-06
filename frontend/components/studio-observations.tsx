'use client'

import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/client'
import { hostResources, retrieval } from '@/lib/contracts'
import { Empty, Failure, Loading } from './ui'

const measured = (value:number|null, unit:string) =>
  value === null ? 'Unavailable' : value.toLocaleString(undefined,{maximumFractionDigits:1}) + unit

export function HostTelemetry() {
  const query = useQuery({
    queryKey:['host-resources'], queryFn:({signal})=>api('system/resources',hostResources,{signal}),
    staleTime:15000, refetchInterval:15000,
  })
  const data = query.data
  return <section className="panel stack"><h2>Live host measurements</h2>
    <p>Host-wide activity includes other processes. GPU readings are for NVIDIA device index 0 when the driver exposes them.</p>
    {query.error ? <Failure error={query.error}/> : !data ? <Loading/> : <>
      <ul className="distribution host-meters">{([
        ['CPU utilization',data.cpu_percent],['RAM utilization',data.ram_percent],
        ['GPU utilization',data.gpu_utilization_percent],['VRAM utilization',data.gpu_memory_percent],
      ] as const).map(([label,value])=><li key={label}><span>{label}</span><strong>{measured(value,'%')}</strong>
        {value!==null && <progress aria-label={label} max={100} value={value}/>}</li>)}</ul>
      <div className="fact-grid">
        <div><span>Available RAM</span><strong>{measured(data.ram_available_bytes === null ? null : data.ram_available_bytes / 2**30,' GiB')}</strong></div>
        <div><span>VRAM used / total</span><strong>{measured(data.gpu_memory_mib,' MiB')} / {measured(data.gpu_memory_total_mib,' MiB')}</strong></div>
        <div><span>GPU temperature</span><strong>{measured(data.gpu_temperature_c,' °C')}</strong></div>
      </div>
      <small>Sampled <time dateTime={data.sampled_at}>{new Date(data.sampled_at).toLocaleString()}</time></small>
    </>}
  </section>
}

export function RetrievalInspector({id,active=false}: {id:string; active?:boolean}) {
  const query = useQuery({
    queryKey:['retrieval',id,active], queryFn:({signal})=>api('graphs/'+id+'/retrieval',retrieval,{signal}),
    refetchInterval:active ? 5000 : false,
  })
  return <section className="panel stack"><h2>Retrieved evidence</h2>
    <p>Cosine similarity measures alignment between query and chunk embeddings. Factual verification and calibrated answer confidence are separate.</p>
    {query.error ? <Failure error={query.error}/> : !query.data ? <Loading/> :
      query.data.batches.length === 0 ? <Empty>No retrieval results recorded for this execution.</Empty> :
      <div className="table-scroll"><table><thead><tr><th scope="col">Retrieval step</th><th scope="col">Source</th><th scope="col">Chunk ID</th><th scope="col">Cosine similarity</th></tr></thead>
        <tbody>{query.data.batches.flatMap(batch=>batch.chunks.map(chunk=><tr key={batch.sequence+'-'+chunk.chunk_id}>
          <td>{batch.node_id === 'retry-retrieve' ? 'Escalation selection' : 'Initial search'}</td>
          <th scope="row">{chunk.source}</th><td><code>{chunk.chunk_id}</code></td>
          <td>{chunk.similarity === null ? 'Unavailable' : chunk.similarity.toFixed(4)}</td>
        </tr>))}</tbody></table></div>}
  </section>
}
