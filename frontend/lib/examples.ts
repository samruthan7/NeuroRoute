export const examples = [
  { name:'Direct symbolic computation', text:'Compute 37 × 16 exactly.', expression:'37*16' },
  { name:'Small-model generation', text:'Explain why a bicycle stays upright while moving in one paragraph.', mode:'fixed-fast' },
  { name:'Strong-model generation', text:'Compare breadth-first and depth-first search in three short sentences.', mode:'fixed-strong' },
  { name:'Symbolic-assisted explanation', text:'Explain the exact result of 24 × 17.', expression:'24*17', explain:true },
  { name:'Parallel calculations', text:'Compute both expressions independently.', expression:'82+19', second:'19*8' },
  { name:'Exact verification', text:'Compute 12 × 14 exactly.', expression:'12*14', verify:true },
  { name:'Arithmetic escalation candidate', text:'Compute 783 × 176 exactly.', expression:'783*176', verify:true, speculative:true },
  { name:'Evidence retrieval', text:'What is the observatory’s maintenance code? Cite the source.', verify:true },
  { name:'Budget rejection', text:'Explain one benefit of memoization.', deadline:0.1 },
  { name:'Cancellation practice', text:'Write a short technical overview of queueing systems.', tokens:256 },
]
export type Example = (typeof examples)[number]
