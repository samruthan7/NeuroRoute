import { expect,test } from 'vitest'
import data from '@/lib/recorded-traces'
import { filterCandidate,stateAt,trace } from '@/lib/recorded-studio'

test('recorded journals preserve event order and all three real revision types',()=>{
  const rows = data.map(row=>trace.parse(row))
  expect(rows).toHaveLength(5)
  const reasons = new Set()
  for (const row of rows) {
    expect(row.events.every((event,index)=>index===0 || event.sequence>row.events[index-1].sequence)).toBe(true)
    expect(stateAt(row,0).states.size).toBe(0)
    const last = stateAt(row,row.events.length)
    expect(last.visible.at(-1)?.kind).toBe('graph.'+row.status)
    for (const item of last.visible) if (item.kind==='escalation.requested') reasons.add(item.payload.action)
    if (last.visible.some(event=>event.kind==='graph.revised')) expect(last.definition.revision).toBeGreaterThan(row.definition.revision)
  }
  expect(reasons).toEqual(new Set(['symbolic_correction','larger_model','additional_retrieval']))
  expect(JSON.stringify(data)).not.toMatch(/"(?:owner_id|document_id|chunk_id|run_id|credential_digest)"/)
})

test('budget screen distinguishes unavailable estimates and expired constraints',()=>{
  expect(filterCandidate('qwen-strong',{eligible:true,latency:7000,budget_latency:9000,output_cap:256},{ms:8000,tokens:64,allowStrong:false})).toEqual([
    'Strong model disabled','Predicted latency exceeds the limit','Recorded output cap exceeds the limit',
  ])
  expect(filterCandidate('qwen-fast',{eligible:true},{ms:10000,tokens:256,allowStrong:true})).toEqual([
    'Latency estimate unavailable','Output cap unavailable',
  ])
})
