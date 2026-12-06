import { expect,test } from '@playwright/test'

test('two anonymous visitors can replay independently with the inference backend unavailable',async ({browser,baseURL})=>{
  const contexts = await Promise.all([browser.newContext({baseURL}),browser.newContext({baseURL,viewport:{width:390,height:844}})])
  try {
    const [desktop,mobile] = await Promise.all(contexts.map(context=>context.newPage()))
    for (const page of [desktop,mobile]) {
      await page.route('**/api/public-status',route=>route.fulfill({status:503}))
      await page.goto('/studio')
      await expect(page).toHaveURL(/\/replay$/)
      await expect(page.getByText('Live backend unavailable.',{exact:true})).toBeVisible()
      await expect(page.getByRole('heading',{name:'Guided Demo'})).toBeVisible()
    }
    await desktop.getByLabel('Example task').selectOption('stronger')
    await desktop.getByRole('button',{name:'Revision 1',exact:true}).click()
    await expect(desktop.getByRole('status').filter({hasText:'graph.revised'})).toBeVisible()
    await expect(mobile.getByText('Before first event',{exact:true})).toBeVisible()
    await desktop.getByRole('button',{name:'Back',exact:true}).click()
    await expect(desktop.getByRole('status').filter({hasText:'escalation.requested'})).toBeVisible()
    const download = desktop.waitForEvent('download')
    await desktop.getByRole('button',{name:'Download report'}).click()
    expect((await download).suggestedFilename()).toBe('neuroroute-recorded-stronger.json')
    expect((await desktop.request.get('/api/studio/graphs')).status()).toBe(401)
    expect((await mobile.request.get('/api/studio/graphs')).status()).toBe(401)
    expect(await mobile.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
    await desktop.screenshot({path:'../.runtime/recorded-demo-desktop.png',fullPage:true})
    await mobile.screenshot({path:'../.runtime/recorded-demo-mobile.png',fullPage:true})
    await mobile.goto('/requirements')
    await expect(mobile.getByRole('heading',{name:'Technical evaluation'})).toBeVisible()
    await mobile.goto('/evaluation')
    await expect(mobile.getByRole('columnheader',{name:'Observed input tokens'})).toBeAttached()
  } finally {
    await Promise.all(contexts.map(context=>context.close()))
  }
})
