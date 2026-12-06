import { test, expect, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'

test('landing, mobile layout and anonymous rejection',async ({page,request})=>{
  await page.goto('/')
  await expect(page.getByRole('heading',{name:'Adaptive inference. Visible decisions.'})).toBeVisible()
  await expect(page.getByText('Statistical superiority was not established.',{exact:false})).toBeVisible()
  const timing = await page.evaluate(()=>{
    const entry = performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming
    return {responseStart:Math.round(entry.responseStart),domContentLoaded:Math.round(entry.domContentLoadedEventEnd)}
  })
  console.log('Local landing navigation milliseconds',timing)
  await page.screenshot({path:'../.runtime/studio-playwright/landing.png',fullPage:true})
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByRole('link',{name:'Launch Studio'}).first().click()
  await expect(page).toHaveURL(/replay$/)
  expect((await request.get('/api/studio/graphs')).status()).toBe(401)
  expect((await request.get('/api/studio-benchmark')).status()).toBe(401)
  expect((await request.post('/api/session',{headers:{Origin:'http://example.invalid'},data:{}})).status()).toBe(403)
})
test('public recorded evaluation shows all policies on desktop and mobile', async ({page})=>{
  await page.setViewportSize({width:1440,height:1000})
  await page.goto('/evaluation')
  await expect(page.getByRole('heading',{name:'Five policies, one held-out comparison'})).toBeVisible()
  await expect(page.getByRole('region',{name:'Scrollable primary policy outcomes'}).locator('tbody tr')).toHaveCount(5)
  await expect(page.getByText('R6 performance acceptance remains open.')).toBeVisible()
  await page.screenshot({path:'../.runtime/gateway-playwright/evaluation-desktop.png',fullPage:true})
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.screenshot({path:'../.runtime/gateway-playwright/evaluation-mobile.png',fullPage:true})
})
const live = process.env.STUDIO_LIVE_TESTS === '1'
async function signIn(page:Page, name:string) {
  const token = readFileSync('../.runtime/'+name+'.token','utf8').trim()
  // Use the real session boundary without passing the bearer through Playwright action logs.
  const response = await page.request.post('/api/session',{headers:{Origin:'http://localhost:3100'},data:{token}})
  expect(response.status()).toBe(200)
}
test('live symbolic graph, interrupted browser stream, verification, history and owner isolation',async ({page,browser})=>{
  test.skip(!live,'Requires the local backend and workspace tokens.')
  await signIn(page,'isolation-a')
  await page.addInitScript(()=>{
    const original = window.fetch.bind(window)
    let interrupted = false
    window.fetch = async (...args)=>{
      const response = await original(...args)
      if (interrupted || !String(args[0]).endsWith('/events') || !response.body) return response
      interrupted = true
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      return new Response(new ReadableStream({
        async start(controller) {
          let buffer = ''
          while (!buffer.includes('\n\n')) {
            const {done,value} = await reader.read()
            if (done) break
            buffer += decoder.decode(value,{stream:true})
          }
          controller.enqueue(new TextEncoder().encode(buffer.split('\n\n')[0]+'\n\n'))
          controller.close()
          await reader.cancel()
        },
      }),{status:response.status,headers:response.headers})
    }
  })
  const cursors:string[]=[]
  page.on('request',(request)=>{
    if (request.url().endsWith('/events')) cursors.push(request.headers()['last-event-id'])
  })
  await page.goto('/studio/overview')
  await expect(page.getByRole('heading',{name:'Component registry'})).toBeVisible()
  await expect(page.getByRole('heading',{name:'Inspect an execution'})).toBeVisible()
  await page.screenshot({path:'../.runtime/gateway-playwright/overview-desktop.png',fullPage:true})
  await page.setViewportSize({width:390,height:844})
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.screenshot({path:'../.runtime/gateway-playwright/overview-mobile.png',fullPage:true})
  await page.setViewportSize({width:1280,height:720})
  await page.getByRole('link',{name:'Execution Playground'}).click()
  await page.getByLabel('Illustrative example').selectOption({label:'Exact verification'})
  await page.getByRole('button',{name:'Compile graph'}).click()
  await expect(page.getByLabel('Computational graph')).toBeVisible()
  await page.getByRole('button',{name:'Execute',exact:true}).click()
  await expect(page).toHaveURL(/graph\?execution=/)
  const execution = new URL(page.url()).searchParams.get('execution')!
  await expect(page.getByText('Exact result: 168',{exact:true})).toBeVisible({timeout:45000})
  await expect(page.getByText('Journal complete')).toBeVisible()
  expect(cursors).toContain('1')
  await page.getByRole('button',{name:'Fit View'}).focus()
  await expect(page.getByRole('button',{name:'Fit View'})).toBeFocused()
  await page.screenshot({path:'../.runtime/studio-playwright/live-symbolic.png',fullPage:true})
  await page.getByRole('link',{name:'Verification Inspector'}).click()
  await expect(page.getByText('ACCEPT',{exact:true})).toBeVisible()
  await page.getByRole('link',{name:'Escalation Timeline'}).click()
  await expect(page.getByText('No matching journal events recorded.')).toBeVisible()
  await page.getByRole('link',{name:'Execution History'}).click()
  await expect(page).toHaveURL(/studio\/history\?execution=/)
  await page.reload()
  await expect(page.getByRole('link',{name:execution.slice(0,8)})).toBeVisible()
  const other = await browser.newPage({baseURL:'http://localhost:3100'})
  await signIn(other,'isolation-b')
  expect((await other.request.get('/api/studio/graphs/'+execution)).status()).toBe(404)
  expect((await other.request.get('/api/studio/graphs/'+execution+'/events')).status()).toBe(404)
  const history = await other.request.get('/api/studio/graphs')
  expect(await history.text()).not.toContain(execution)
  await other.close()
})
test('live owner sees primary and separate recovery results',async ({page})=>{
  test.skip(!live,'Requires the local benchmark publication.')
  await signIn(page,process.env.STUDIO_TEST_BENCHMARK_OWNER ?? 'isolation-a')
  await page.goto('/studio/benchmark')
  await expect(page.getByRole('table',{name:'Primary policy outcomes'})).toBeVisible({timeout:20000})
  await expect(page.getByText('19/30 (63.3%)')).toBeVisible()
  await expect(page.getByRole('heading',{name:'Ablation experiments'})).toBeVisible()
  await page.getByLabel('Chart metric').selectOption('latency')
  await page.screenshot({path:'../.runtime/studio-playwright/benchmark.png',fullPage:true})
})
test('live cancellation reaches durable terminal state',async ({page})=>{
  test.skip(!live,'Requires the local graph provider.')
  await signIn(page,'isolation-a')
  await page.goto('/studio/playground')
  await page.getByLabel('Illustrative example').selectOption({label:'Cancellation practice'})
  await page.getByRole('button',{name:'Execute',exact:true}).click()
  await page.getByRole('button',{name:'Cancel execution'}).click()
  await expect(page.getByText('cancelled',{exact:true}).first()).toBeVisible()
  await expect(page.getByText('Journal complete')).toBeVisible()
})

test('live fixed model run renders its answer and provider telemetry',async ({page})=>{
  test.skip(!live,'Requires the local Qwen provider.')
  await signIn(page,'isolation-a')
  await page.goto('/studio/playground')
  await page.getByLabel('Illustrative example').selectOption({label:'Small-model generation'})
  await page.getByLabel('Output token cap').fill('32')
  await page.getByRole('button',{name:'Execute',exact:true}).click()
  await expect(page).toHaveURL(/playground\?run=/)
  await expect(page.locator('.answer')).not.toBeEmpty({timeout:60000})
  await expect(page.getByText('Observed attempt telemetry')).toBeVisible()
  await page.getByLabel('Illustrative example').selectOption({label:'Strong-model generation'})
  await page.getByLabel('Output token cap').fill('32')
  const first = page.url()
  await page.getByRole('button',{name:'Execute',exact:true}).click()
  await expect(page).not.toHaveURL(first)
  await expect(page.locator('.answer')).not.toBeEmpty({timeout:65000})
  await expect(page.getByText('Observed attempt telemetry')).toBeVisible()
})

test('live evidence ingestion and retrieval remain owner scoped',async ({page,browser})=>{
  test.skip(!live,'Requires the local MiniLM provider and workspace tokens.')
  await signIn(page,'isolation-a')
  const draft = '000 Studio example ' + Date.now()
  await page.goto('/studio/evidence')
  await page.getByLabel('Source name').fill(draft)
  await page.getByLabel('Source text').fill('The Pine observatory maintenance code is LARK-72.')
  const receipt = page.waitForResponse((response)=>response.url().endsWith('/api/studio/evidence') && response.request().method()==='POST')
  await page.getByRole('button',{name:'Ingest evidence'}).click()
  const stored = await receipt
  expect(stored.status()).toBe(201)
  const document = (await stored.json()).document_id
  await expect(page.getByText(draft,{exact:true})).toBeVisible({timeout:20000})
  await page.getByRole('link',{name:'Execution Playground'}).click()
  await page.getByLabel('Illustrative example').selectOption({label:'Evidence retrieval'})
  await page.getByText('Evidence and retry budgets',{exact:true}).click()
  await page.getByLabel('Workspace evidence').selectOption(document)
  await page.getByLabel('Retrieval retry tokens').fill('32')
  await page.getByRole('button',{name:'Execute',exact:true}).click()
  await expect(page).toHaveURL(/graph\?execution=/)
  await expect(page.getByText('Journal complete')).toBeVisible({timeout:90000})
  const id = new URL(page.url()).searchParams.get('execution')
  const nodeEvents = await page.request.get('/api/studio/graphs/'+id+'/nodes')
  expect(await nodeEvents.text()).toContain('The Pine observatory maintenance code is LARK-72.')
  const retrieved = await page.request.get('/api/studio/graphs/'+id+'/retrieval')
  expect(retrieved.status()).toBe(200)
  const scores = await retrieved.json()
  expect(scores.metric).toBe('cosine_similarity')
  expect(scores.batches[0].chunks[0].document_id).toBe(document)
  expect(scores.batches[0].chunks[0].similarity).toEqual(expect.any(Number))
  const other = await browser.newPage({baseURL:'http://localhost:3100'})
  await signIn(other,'isolation-b')
  expect((await other.request.get('/api/studio/graphs/'+id+'/retrieval')).status()).toBe(404)
  expect(await (await other.request.get('/api/studio/evidence')).text()).not.toContain(document)
  const foreign = await other.request.post('/api/studio/graphs/compile',{
    headers:{Origin:'http://localhost:3100'},
    data:{text:'Read the source.',document_id:document},
  })
  expect(foreign.status()).toBe(404)
  await other.close()
})

test('fixture revision keeps completed nodes and displays recorded abstention',async ({page})=>{
  test.skip(!live,'Uses real workspace sign-in and deterministic graph fixture responses.')
  await signIn(page,'isolation-a')
  const id = 'a1111111-1111-4111-8111-111111111111'
  const node = (id:string,dependencies:string[])=>({id,operation:'analysis',component:null,dependencies,resource:'internal',output:['text']})
  const definition = {id,revision:0,family:'language',verify_answer:true,outputs:['answer'],nodes:[node('input',[]),node('answer',['input'])]}
  const revision = {...definition,revision:1,nodes:[...definition.nodes,node('retry',['answer'])]}
  const events = [
    {kind:'node.completed',node_id:'input',payload:{}},
    {kind:'escalation.requested',node_id:null,payload:{reason:'fixture_retry'}},
    {kind:'graph.revised',node_id:null,payload:{definition:revision,retained:['input']}},
    {kind:'graph.abstained',node_id:null,payload:{outputs:{},verification:{decision:{action:'ABSTAIN',reason:'fixture_only'}}}},
  ]
  await page.route('**/api/studio/graphs/'+id,(route)=>route.fulfill({
    json:{id,definition,status:'abstained',routing:{},event_cursor:events.length},
  }))
  await page.route('**/api/studio/graphs/'+id+'/events',(route)=>route.fulfill({
    contentType:'text/event-stream',
    body:events.map((event,index)=>{
      const sequence = index+1
      return 'id: '+sequence+'\ndata: '+JSON.stringify({...event,sequence,graph_id:id,created_at:'2026-12-05T00:00:00Z'})+'\n\n'
    }).join(''),
  }))
  await page.goto('/studio/graph?execution='+id)
  await expect(page.getByText('Current revision 1',{exact:false})).toBeVisible()
  await expect(page.getByRole('option',{name:'retry',exact:true})).toBeAttached()
  await page.getByLabel('Graph revision').selectOption('0')
  await expect(page.getByRole('option',{name:'retry',exact:true})).toHaveCount(0)
  await page.getByRole('link',{name:'Escalation Timeline'}).click()
  await expect(page.getByText('escalation.requested',{exact:true})).toBeVisible()
  await expect(page.getByText('ABSTAIN',{exact:true})).toBeVisible()
})

test('live truncated candidate triggers an exact symbolic revision',async ({page})=>{
  test.skip(!live,'Requires the real generation and symbolic services.')
  await signIn(page,'isolation-a')
  await page.goto('/studio/playground')
  await page.getByLabel('Illustrative example').selectOption({label:'Arithmetic escalation candidate'})
  await page.getByRole('textbox',{name:'Task',exact:true}).fill('Evaluate (9973*9931+9217)/(11*13) exactly.',{timeout:5000})
  await page.getByRole('textbox',{name:'Expression',exact:true}).fill('(9973*9931+9217)/(11*13)',{timeout:5000})
  await page.getByLabel('Output token cap').fill('4')
  await page.getByLabel('Deadline (seconds)').fill('120')
  await page.getByRole('button',{name:'Execute',exact:true}).click()
  await expect(page).toHaveURL(/graph\?execution=/)
  await expect(page.getByText('Journal complete')).toBeVisible({timeout:95000})
  await expect(page.getByText('Current revision 1',{exact:false})).toBeVisible()
  await expect(page.getByText('ACCEPT',{exact:true})).toBeVisible()
  await page.getByRole('link',{name:'Escalation Timeline'}).click()
  await expect(page.getByText('escalation.requested',{exact:true})).toBeVisible()
  await expect(page.getByText('graph.revised',{exact:true})).toBeVisible()
  await page.screenshot({path:'../.runtime/studio-playwright/live-escalation.png',fullPage:true})
})
