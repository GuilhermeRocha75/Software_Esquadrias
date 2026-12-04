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
    await use(page)
  },
})
