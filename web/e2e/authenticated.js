import { test as base, expect } from '@playwright/test'
import { DEMO_COMPANY_ID } from '../src/productionOrderRequest.js'

export { expect }
export const test = base.extend({
  page: async ({ page }, use) => {
    await page.addInitScript(() => sessionStorage.setItem('esquadrias.session', 'test-session'))
    await page.route('**/api/v1/session', route => route.fulfill({ json: {
      id: 'test-member', company_id: DEMO_COMPANY_ID, username: 'test', company: 'Empresa de testes',
    } }))
    await page.route('**/api/v1/customers', route => route.fulfill({ json: [] }))
    // The rendering suite uses fixture data and real renderers. Database-backed
    // versioning and PDF retrieval are exercised separately by accounts.spec.js.
    await page.route('**/api/v1/quotations', async route => {
      const draft = route.request().postDataJSON()
      await route.fulfill({ json: { number: draft.quote.number, quotationId: draft.quotation_id,
        version: 1, versionId: 'fixture-version' } })
    })
    for (const path of ['quotes/full-pdf','production-orders/pdf','production-orders/pdf-readiness']) {
      await page.route('**/api/v1/' + path, route => {
        const headers = { ...route.request().headers() }
        delete headers['x-quotation-version']
        return route.continue({ headers })
      })
    }
    await use(page)
  },
})
