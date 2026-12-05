'use client'
import { useMemo, useState } from 'react'
import { Background, Controls, MiniMap, Position, ReactFlow } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { layout } from '@/lib/journal'
import type { Graph, JournalEvent } from '@/lib/contracts'
import { Details, Label } from './ui'

function DiagramRevision({definition,states}: {definition: Graph; states:Map<string,JournalEvent>}) {
  const [selected,setSelected] = useState('')
  const items = useMemo(()=>layout(definition),[definition])
  const nodes = useMemo(()=>items.map(({node,position})=>{
    const state = states.get(node.id)?.kind.replace('node.','') ?? 'planned'
    return {id:node.id,position,data:{label:<><strong>{node.component ?? node.operation}</strong><span>{node.id}</span><Label value={state}/></>},
      className:'flow-node flow-' + state,sourcePosition:Position.Right,targetPosition:Position.Left}
  }),[items,states])
  const edges = useMemo(()=>definition.nodes.flatMap((node)=>node.dependencies.map((parent)=>({
    id:parent+'-'+node.id,source:parent,target:node.id,style:{stroke:selected === node.id || selected === parent ? '#38bdf8' : undefined},
  }))),[definition,selected])
  const focus = definition.nodes.find((node)=>node.id===selected)
  const result = focus ? states.get(focus.id) : undefined
  return <div className="stack"><div className="flow" aria-label="Computational graph"><ReactFlow nodes={nodes} edges={edges} fitView minZoom={0.05} maxZoom={2}
      nodesDraggable={false} nodesConnectable={false} onNodeClick={(_,node)=>setSelected(node.id)} onSelectionChange={({nodes})=>setSelected(nodes[0]?.id ?? '')}
      proOptions={{hideAttribution:true}}><Background color="var(--line)"/><Controls showInteractive={false}/><MiniMap style={{width:130,height:85}} nodeColor="var(--accent)" maskColor="var(--raised)" pannable zoomable/></ReactFlow></div>
    <div className="actions" aria-label="Graph status legend">{['planned','started','completed','failed','skipped'].map((value)=><Label key={value} value={value}/>)}</div>
    <label>Inspect node<select value={selected} onChange={(event)=>setSelected(event.target.value)}><option value="">Choose a node</option>{definition.nodes.map((node)=><option key={node.id}>{node.id}</option>)}</select></label>
    {focus && <section className="panel"><h3>{focus.id}</h3><p>{focus.component ?? focus.operation} · {focus.resource} · Output fields {focus.output.join(', ')}</p>
      <p>Dependencies {focus.dependencies.join(', ') || 'none'}</p>
      <Details title="Typed definition" value={focus}/>{result && <Details title="Node outcome, timing and output" value={result.payload}/>}</section>}
  </div>
}
export default function Diagram(props: {definition:Graph;states:Map<string,JournalEvent>}) {
  return <DiagramRevision key={props.definition.id + ':' + props.definition.revision} {...props}/>
}
