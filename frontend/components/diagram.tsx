'use client'
import { useMemo, useState, useSyncExternalStore } from 'react'
import { Background, ControlButton, Controls, MarkerType, MiniMap, Position, ReactFlow, useReactFlow } from '@xyflow/react'
import { Braces, Cpu, Database, GitBranch, Maximize, Minus, Plus, ShieldCheck } from 'lucide-react'
import '@xyflow/react/dist/style.css'
import { layout } from '@/lib/journal'
import type { Graph, JournalEvent } from '@/lib/contracts'
import { Details, Label } from './ui'
type NodeStates = ReadonlyMap<string,Pick<JournalEvent,'kind'|'payload'>>

const compactQuery = '(max-width: 700px)'
const isCompact = () => window.matchMedia(compactQuery).matches
const subscribeCompact = (change:()=>void) => {
  const query = window.matchMedia(compactQuery)
  query.addEventListener('change',change)
  return ()=>query.removeEventListener('change',change)
}

function GraphControls() {
  const {zoomIn,zoomOut,fitView} = useReactFlow()
  return <Controls showZoom={false} showFitView={false} showInteractive={false}>
    <ControlButton title="Zoom In" aria-label="Zoom In" onClick={()=>void zoomIn()}><Plus size={17}/></ControlButton>
    <ControlButton title="Zoom Out" aria-label="Zoom Out" onClick={()=>void zoomOut()}><Minus size={17}/></ControlButton>
    <ControlButton title="Fit View" aria-label="Fit View" onClick={()=>void fitView({padding:.18,maxZoom:1.12})}><Maximize size={16}/></ControlButton>
  </Controls>
}

function DiagramRevision({definition,states}: {definition:Graph;states:NodeStates}) {
  const [selected,setSelected] = useState('')
  const compact = useSyncExternalStore(subscribeCompact,isCompact,()=>false)
  const items = useMemo(()=>layout(definition),[definition])
  const nodes = useMemo(()=>items.map(({node,position})=>{
    const state = states.get(node.id)?.kind.replace('node.','') ?? 'planned'
    const kind = node.component?.startsWith('qwen') ? 'model' : node.component==='symbolic' ? 'symbolic' :
      node.component==='minilm' || node.operation.includes('retriev') ? 'evidence' : node.operation.includes('verif') ? 'verify' : 'internal'
    const Icon = {model:Cpu,symbolic:Braces,evidence:Database,verify:ShieldCheck,internal:GitBranch}[kind]
    return {id:node.id,position:compact ? {x:position.y*2,y:position.x*.51} : position,data:{label:<><div className="flow-title"><Icon size={14}/><strong>{node.component ?? node.operation}</strong></div><span className="flow-id">{node.id}</span><Label value={state}/></>},
      selected:selected===node.id,className:'flow-node flow-'+state+' flow-kind-'+kind,sourcePosition:compact ? Position.Bottom : Position.Right,targetPosition:compact ? Position.Top : Position.Left}
  }),[compact,items,selected,states])
  const edges = useMemo(()=>definition.nodes.flatMap((node)=>node.dependencies.map((parent)=>{
    const highlight = selected===node.id || selected===parent
    const color = highlight ? 'var(--accent)' : 'var(--graph-wire)'
    return {id:parent+'-'+node.id,source:parent,target:node.id,style:{stroke:color,strokeWidth:highlight?2:1.4},
      markerEnd:{type:MarkerType.ArrowClosed,color,width:16,height:16},animated:states.get(node.id)?.kind==='node.started'}
  })),[definition,selected,states])
  const focus = definition.nodes.find((node)=>node.id===selected)
  const result = focus ? states.get(focus.id) : undefined
  return <div className="stack diagram-workbench">
    <div className="flow" aria-label="Computational graph"><ReactFlow key={String(compact)} nodes={nodes} edges={edges} fitView fitViewOptions={{padding:.18,maxZoom:1.12}} minZoom={.05} maxZoom={2}
      nodesDraggable={false} nodesConnectable={false} onNodeClick={(_,node)=>setSelected(node.id)} onSelectionChange={({nodes})=>setSelected(nodes[0]?.id ?? '')}
      proOptions={{hideAttribution:true}}><Background gap={22} color="var(--graph-grid)"/><GraphControls/><MiniMap style={{width:112,height:68}} nodeColor="var(--accent)" maskColor="var(--raised)" pannable zoomable/></ReactFlow></div>
    <div className="actions" aria-label="Graph status legend">{['planned','started','completed','failed','skipped'].map((value)=><Label key={value} value={value}/>)}</div>
    <section className="node-inspector stack">
      <label>Inspect node<select value={selected} onChange={(event)=>setSelected(event.target.value)}><option value="">Choose a node</option>{definition.nodes.map((node)=><option key={node.id}>{node.id}</option>)}</select></label>
      {focus ? <div className="stack"><h3>{focus.id}</h3><p>{focus.component ?? focus.operation} · {focus.resource} · Output fields {focus.output.join(', ')}</p>
        <p>Dependencies {focus.dependencies.join(', ') || 'none'}</p>
        <Details title="Typed definition" value={focus}/>{result && <Details title="Node outcome, timing and output" value={result.payload}/>}</div>
        : <p>Select a node to inspect its dependencies, typed ports and recorded output.</p>}
    </section>
  </div>
}

export default function Diagram(props: {definition:Graph;states:NodeStates}) {
  return <DiagramRevision key={props.definition.id+':'+props.definition.revision} {...props}/>
}
