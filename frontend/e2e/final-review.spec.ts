import { readFileSync } from 'node:fs'
import { createCipheriv, randomBytes } from 'node:crypto'
import { expect, test, type Page } from '@playwright/test'

const id = 'a1111111-1111-4111-8111-111111111111'
const timestamp = '2026-12-05T10:00:00Z'
const captures = '../.runtime/studio-final'

async function fixtureSession(page:Page) {
  const origin = 'http://localhost:3100'
  if (process.env.STUDIO_FIXTURE_LIVE_AUTH === '1') {
    const token = readFileSync('../.runtime/isolation-a.token','utf8').trim()
    const response = await page.request.post('/api/session',{headers:{Origin:origin},data:{token}})
    expect(response.status()).toBe(200)
    return
  }
  const key = Buffer.from(process.env.STUDIO_PLAYWRIGHT_SESSION_KEY!, 'hex')
  const nonce = randomBytes(12)
  const cipher = createCipheriv('aes-256-gcm', key, nonce)
  const ciphertext = Buffer.concat([cipher.update(JSON.stringify({token:'a'.repeat(43),expires:Date.now()+60000})),cipher.final()])
  await page.context().addCookies([{name:'neuroroute_session',value:Buffer.concat([nonce,cipher.getAuthTag(),ciphertext]).toString('base64url'),url:origin,httpOnly:true}])
}

test('production Studio visual review with synthetic workspace data',async ({page})=>{
  test.skip(process.env.STUDIO_LIVE_TESTS === '1','Run independently from the real workspace suite.')
  await fixtureSession(page)
  const node = (id:string,dependencies:string[])=>({id,operation:'analysis',component:null,dependencies,resource:'internal',output:['text']})
  const definition = {id,revision:0,family:'evidence',verify_answer:true,outputs:['answer'],nodes:[node('analysis',[]),node('answer',['analysis'])]}
  const revised = {...definition,revision:1,nodes:[...definition.nodes,node('retry',['answer'])]}
  const events = [
    {kind:'graph.started',node_id:null,payload:{}},
    {kind:'node.completed',node_id:'analysis',payload:{}},
    {kind:'escalation.requested',node_id:null,payload:{reason:'fixture_evidence_retry'}},
    {kind:'graph.revised',node_id:null,payload:{definition:revised,retained:['analysis']}},
    {kind:'graph.abstained',node_id:null,payload:{outputs:{},wall_ms:42,verification:{decision:{action:'ABSTAIN',reason:'fixture_only'}}}},
  ]
  const row = {id, family:'evidence', status:'abstained', policy:'capability',created_at:timestamp}
  let resumeHistory:()=>void = ()=>{}
  const holdHistory = new Promise<void>(resolve=>{resumeHistory = resolve})
  await page.route('**/api/studio/**',async route=>{
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/events')) return route.fulfill({contentType:'text/event-stream',
      body:events.map((event,index)=>'id: '+(index+1)+'\ndata: '+JSON.stringify({...event,sequence:index+1,graph_id:id,created_at:timestamp})+'\n\n').join('')})
    if (url.pathname.endsWith('/telemetry')) return route.fulfill({json:{events:[{kind:'graph.abstained',payload:{wall_ms:42,verification:{decision:{action:'ABSTAIN'}}}}]}})
    if (url.pathname.endsWith('/resources')) return route.fulfill({json:{
      scope:'host',sampled_at:timestamp,cpu_percent:14.2,ram_percent:39,ram_available_bytes:8589934592,
      gpu_utilization_percent:0,gpu_memory_mib:384,gpu_memory_total_mib:8192,gpu_memory_percent:4.6875,gpu_temperature_c:null,
    }})
    if (url.pathname.endsWith('/retrieval')) return route.fulfill({json:{metric:'cosine_similarity',batches:[{
      sequence:2,node_id:'retrieve',chunks:[{document_id:id,chunk_id:id,source:'Example source',similarity:0.72}],
    }]}})
    if (url.pathname.endsWith('/'+id)) return route.fulfill({json:{id,definition,status:'abstained',routing:{},event_cursor:events.length}})
    if (url.pathname.endsWith('/graphs')) {
      const values = url.searchParams
      if (values.get('task') === 'loading') {
        await holdHistory
        return route.fulfill({json:[]})
      }
      if (values.get('task') === 'error') return route.fulfill({status:503,json:{detail:'fixture_unavailable'}})
      if (values.get('task') === 'empty') return route.fulfill({json:[]})
      if (values.get('task') === 'example %') {
        expect(values.get('status')).toBe('abstained')
        expect(values.get('policy')).toBe('capability')
        expect(values.get('created_from')).toBeTruthy()
        expect(values.get('created_before')).toBeTruthy()
      }
      const rows = values.has('task') || Number(values.get('offset')) > 0 ? [row] : Array.from({length:Number(values.get('limit') || 20)},(_,index)=>({
        ...row,id:index === 0 ? id : 'b'+String(index).padStart(7,'0')+'-1111-4111-8111-111111111111',
      }))
      return route.fulfill({json:rows})
    }
    if (url.pathname.endsWith('/components')) return route.fulfill({json:{components:[]}})
    if (url.pathname.endsWith('/nli')) return route.fulfill({json:{registered:true,available:true,status:'initialized',observed_at:timestamp,numerical_reliability:null,semantic_acceptance:false}})
    if (url.pathname.endsWith('/policies') || url.pathname.endsWith('/evidence')) return route.fulfill({json:[]})
    return route.fulfill({json:{status:'ready',database:true,ollama_models:true,dispatcher:true}})
  })
  const metrics = {submitted:2,overall_correct:1,overall_accuracy:0.5,selective_accuracy:1,answer_coverage:0.5,
    statuses:{completed:1,abstained:1},all_submission_latency_ms:{mean:900,median:850,p95:1200},component_counts:{},
    compute:{},verification:{},escalation:{},category:{fixture:{submitted:2,correct:1}},difficulty:{},routing:{}}
  await page.route('**/api/studio-benchmark',route=>route.fulfill({json:{
    publication:{id,provenance:{source:'Synthetic browser fixture'},pareto_policies:['C'],limitations:['Illustrative browser fixture.'],comparisons:[],
      policies:Object.fromEntries(['A','B','C','D','E'].map(policy=>[policy,metrics]))},supplemental:null,
  }}))

  const capture = (name:string)=>page.screenshot({path:captures+'/'+name+'.png',fullPage:true})
  await page.goto('/')
  await expect(page.getByRole('heading',{name:'Adaptive inference. Visible decisions.'})).toBeVisible()
  await capture('landing')
  await page.goto('/studio/overview')
  await expect(page.getByText('Registered · Initialized in a prior worker')).toBeVisible()
  await capture('overview-dark-fixture')
  const theme = page.getByRole('button',{name:'Toggle light and dark theme'})
  await theme.click()
  await expect(page.locator('html')).toHaveAttribute('data-theme','light')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme','light')
  await capture('overview-light-fixture')
  await theme.click()
  for (const [section,heading] of [['graph','evidence graph'],['verification','Retrieved evidence'],['escalation','Escalation journal'],['resources','Live host measurements'],['evidence','Retrieved evidence'],['benchmark','Primary held-out experiment']]) {
    await page.goto('/studio/'+section+'?execution='+id)
    await expect(page.getByRole('heading',{name:heading,exact:true})).toBeVisible()
    if (section === 'graph') {
      await expect(page.getByRole('button',{name:'Fit View'})).toBeVisible()
      await page.getByLabel('Graph revision').selectOption('0')
      await expect(page.getByRole('option',{name:'retry',exact:true})).toHaveCount(0)
    }
    if (['verification','evidence'].includes(section)) await expect(page.getByText('0.7200')).toBeVisible()
    if (section === 'resources') {
      await expect(page.getByText('14.2%')).toBeVisible()
      await expect(page.getByText('Unavailable',{exact:true}).first()).toBeVisible()
    }
    if (section === 'benchmark') await expect(page.getByRole('table',{name:'Primary policy outcomes'})).toBeVisible()
    await capture(section+'-fixture')
  }

  await page.goto('/studio/history')
  await page.getByRole('button',{name:'Next'}).click()
  await expect(page.getByText('Page 2')).toBeVisible()
  await expect(page.getByRole('button',{name:'Next'})).toBeDisabled()
  await page.getByLabel('Task search').fill('example %')
  await page.getByLabel('Status').selectOption('abstained')
  await page.getByLabel('Routing policy').selectOption('capability')
  await page.getByLabel('From date').fill('2026-12-05')
  await page.getByLabel('Through date').fill('2026-12-05')
  await page.getByRole('button',{name:'Apply filters'}).click()
  await expect(page.getByText('Page 1')).toBeVisible()
  await expect(page.getByRole('link',{name:id.slice(0,8)})).toBeVisible()
  await capture('history-fixture')
  for (const [query,expected] of [['empty','No graph executions on this page.'],['error','The backend or a required dependency is unavailable.']]) {
    await page.getByLabel('Task search').fill(query)
    await page.getByRole('button',{name:'Apply filters'}).click()
    await expect(page.getByText(expected,{exact:false})).toBeVisible()
    await capture('history-'+query+'-fixture')
  }
  await page.getByLabel('Task search').fill('loading')
  await page.getByRole('button',{name:'Apply filters'}).click()
  try {
    await expect(page.getByText('Loading workspace data…')).toBeVisible()
    await capture('history-loading-fixture')
  } finally {
    resumeHistory()
  }
  await page.setViewportSize({width:390,height:844})
  await page.goto('/studio/resources')
  await expect(page.getByText('14.2%')).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await capture('resources-mobile-fixture')
})
