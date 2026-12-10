import { apiBaseUrl } from './apiHealth'
const base = apiBaseUrl(import.meta.env.VITE_API_URL) + '/api/v1'
export const sessionKey = 'esquadrias.session'

export async function accountRequest(path, method = 'GET', data) {
  const token = sessionStorage.getItem(sessionKey)
  const response = await fetch(base + path, {
    method,
    cache: 'no-store',
    headers: { ...(token && { Authorization: 'Bearer ' + token }), ...(data && { 'Content-Type': 'application/json' }) },
    body: data && JSON.stringify(data),
  })
  if (!response.ok) {
    if (response.status === 401 && token) window.dispatchEvent(new Event('session-expired'))
    if (response.status === 404 && ['/login', '/session'].includes(path)) {
      throw new Error('A API em uso não possui a rota de login. Feche a versão anterior com PARAR_SOFTWARE.bat e abra INICIAR_SOFTWARE.bat na branch do banco de dados.')
    }
    if (response.status === 404 && ['/company/configuration', '/company/catalog'].includes(path)) {
      throw new Error('A API em uso não possui as configurações da empresa. Atualize a branch do banco de dados e reinicie pelo INICIAR_SOFTWARE.bat.')
    }
    const body = await response.json().catch(() => ({}))
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Confira os dados e tente novamente.')
  }
  if (response.headers.get('Content-Type')?.startsWith('application/pdf')) return response.blob()
  return response.status === 204 ? null : response.json()
}

export function documentHeaders(version) {
  return { Authorization: 'Bearer ' + sessionStorage.getItem(sessionKey), 'X-Quotation-Version': version }
}
