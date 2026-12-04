import { useEffect, useState } from 'react'
import App from './App'
import { accountRequest, sessionKey as key } from './accountApi'
import './login.css'

export default function AccountGate() {
  const [member, setMember] = useState(null)
  const [busy, setBusy] = useState(!!sessionStorage.getItem(key))
  const [error, setError] = useState('')
  function clear() {
    sessionStorage.removeItem(key)
    setMember(null)
  }
  useEffect(() => {
    let active = true
    window.addEventListener('session-expired', clear)
    if (sessionStorage.getItem(key)) accountRequest('/session')
      .then(value => active && setMember(value))
      .catch(e => active && setError(e.message))
      .finally(() => active && setBusy(false))
    return () => { active = false; window.removeEventListener('session-expired', clear) }
  }, [])
  async function login(event) {
    event.preventDefault()
    const data = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      const { token } = await accountRequest('/login', 'POST', data)
      sessionStorage.setItem(key, token)
      setMember(await accountRequest('/session'))
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  async function logout() {
    try { await accountRequest('/session', 'DELETE') } finally { clear() }
  }
  if (member) return <App key={member.id} member={member} logout={logout} />
  return <main className="login-page"><form className="login-card" onSubmit={login}>
    <span className="eyebrow">SOFTWARE ESQUADRIAS</span><h1>Entrar</h1>
    <label>Usuário<input name="username" autoComplete="username" required autoFocus /></label>
    <label>Senha<input type="password" name="password" autoComplete="current-password" required /></label>
    {error && <p role="alert">{error}</p>}
    <button className="primary" disabled={busy}>{busy ? 'Aguarde…' : 'Entrar'}</button>
  </form></main>
}
