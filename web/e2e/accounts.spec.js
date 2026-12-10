import { test, expect } from '@playwright/test'

test('carteiras isoladas em duas sessões reais', async ({ browser, baseURL }) => {
  test.skip(!process.env.DEMO_PASSWORD_1 || !process.env.DEMO_PASSWORD_2, 'Requer PostgreSQL de teste preparado com --demo.')
  const a = await browser.newPage({ baseURL })
  const b = await browser.newPage({ baseURL })
  async function enter(page, username, password) {
    await page.goto('/')
    await page.getByLabel('Usuário').fill(username)
    const field = page.getByLabel('Senha', { exact: true })
    await field.fill(password)
    await page.getByRole('button', { name: 'Mostrar senha' }).click()
    await expect(field).toHaveAttribute('type', 'text')
    await expect(field).toHaveValue(password)
    await page.getByRole('button', { name: 'Ocultar senha' }).click()
    await expect(field).toHaveAttribute('type', 'password')
    await page.getByRole('button', { name: 'Entrar' }).click()
    await page.getByRole('button', { name: /^Cadastro de Cliente/ }).click()
  }
  const name = 'Cliente ' + crypto.randomUUID()
  try {
    await enter(a, 'adm1', process.env.DEMO_PASSWORD_1)
    await a.getByLabel('Cliente *', { exact: true }).fill(name)
    await a.getByRole('button', { name: 'Salvar cliente' }).click()
    await expect(a.getByText('Cliente salvo na carteira da empresa.')).toBeVisible()
    await enter(b, 'adm2', process.env.DEMO_PASSWORD_2)
    await expect(b.getByLabel('Carteira de clientes')).toBeVisible()
    await expect(b.locator('option').filter({ hasText: name })).toHaveCount(0)
    await a.getByRole('button', { name: 'Sair' }).click()
    await enter(a, 'adm1', process.env.DEMO_PASSWORD_1)
    await a.getByLabel('Carteira de clientes').selectOption({ label: name })
    await expect(a.getByLabel('Cliente *', { exact: true })).toHaveValue(name)
    a.once('dialog', dialog => dialog.accept())
    await a.getByRole('button', { name: 'Excluir cliente' }).click()
    await expect(a.getByText('Cliente excluído.')).toBeVisible()
  } finally { await a.close(); await b.close() }
})
