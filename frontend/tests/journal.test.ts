import { describe, expect, it } from 'vitest'
import { graph, type JournalEvent } from '@/lib/contracts'
import { consume, decodeEvent, layout, revisions } from '@/lib/journal'
const id = '07f33e56-47b0-4b66-98da-da35b7ad1e3d'
const node = (id:string, dependencies:string[]) => ({id,dependencies,operation:'adapter',component:'symbolic',resource:'isolated_cpu',output:['result']})
const initial = graph.parse({id,revision:0,family:'symbolic',nodes:[node('b',['a']),node('a',[])],verify_answer:true,outputs:['b']})
const event = (sequence:number, kind:string, node_id:string|null = null,payload:Record<string,unknown>={}):JournalEvent =>
  ({graph_id:id,sequence,kind,node_id,payload,created_at:'2026-12-05T00:00:00Z'})
const frame = (item:JournalEvent) => 'id: '+item.sequence+'\r\ndata: '+JSON.stringify(item)+'\r\n\r\n'
describe('graph journal',()=>{
  it('lays out typed dependencies independent of node order',()=>{
    expect(layout(initial).map((item)=>item.position.x)).toEqual([220,0])
    expect(()=>layout({...initial,nodes:[node('a',['b']),node('b',['a'])]})).toThrow(/cyclic/)
  })
  it('retains only backend-declared nodes in the revised graph',()=>{
    const original = event(1,'node.completed','a')
    const versions = revisions(initial,[original,event(2,'node.failed','b'),event(3,'graph.revised',null,{
      definition:{...initial,revision:1,nodes:[node('a',[]),node('c',['a'])]},retained:['a'],
    }),event(4,'node.started','c')])
    expect([...versions[0].states.keys()]).toEqual(['a','b'])
    expect([...versions[1].states.keys()]).toEqual(['a','c'])
    expect(versions[1].states.get('a')).toBe(original)
  })
  it('ignores duplicates and rejects gaps or mismatched envelopes',()=>{
    expect(decodeEvent(frame(event(1,'graph.created')),id,1)).toBeUndefined()
    expect(()=>decodeEvent(frame(event(3,'graph.completed')),id,1)).toThrow(/sequence/)
  })
  it('recovers fragmented frames and recognizes a terminal cursor on replay',async()=>{
    const data = ': keepalive\n\n' + frame(event(2,'graph.started')) + frame(event(3,'graph.completed'))
    const stream = new ReadableStream<Uint8Array>({start(controller){
      for (const fragment of [data.slice(0,25),data.slice(25)]) controller.enqueue(new TextEncoder().encode(fragment))
      controller.close()
    }})
    const received:number[]=[]
    expect(await consume(stream,id,1,(item)=>received.push(item.sequence))).toBe(true)
    expect(received).toEqual([2,3])
  })
})
