import { useEffect, useState } from 'react'
import App from './App'
import { accountRequest, sessionKey as key } from './accountApi'
import './login.css'

export default function AccountGate() {
  const [member, setMember] = useState(null)
  const [busy, setBusy] = useState(!!sessionStorage.getItem(key))
  const [error, setError] = useState('')
  const [visible, setVisible] = useState(false)
  const [suggestPassword,setSuggestPassword] = useState(false)
  function clear() {
    setSuggestPassword(false)
    setVisible(false)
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
    setVisible(false)
    setBusy(true)
    setError('')
    try {
      const { token } = await accountRequest('/login', 'POST', data)
      sessionStorage.setItem(key, token)
      const current = await accountRequest('/session')
      for (const [field, empty] of [['quote','{}'],['items','[]'],['op-items','{}']]) {
        localStorage.setItem('software-esquadrias-' + field + ':' + current.company_id, empty)
      }
      setMember(current)
      setSuggestPassword(current.initial_password === true)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  async function logout() {
    try { await accountRequest('/session', 'DELETE') } finally { clear() }
  }
  if (member) return <><App key={member.id} member={member} logout={logout} />
    {suggestPassword && <dialog ref={element => { if (element && !element.open) element.showModal() }}
      onClose={() => setSuggestPassword(false)} aria-labelledby="initial-password">
      <h2 id="initial-password">Sugestão: Alterar Senha Padrão</h2>
      <p>Você pode alterar sua senha em Configurações → Perfil.</p>
      <form method="dialog"><button autoFocus>Entendi</button></form>
    </dialog>}</>
  return <main className="login-page"><form className="login-card" onSubmit={login}>
    <span className="eyebrow">SOFTWARE ESQUADRIAS</span><h1>Entrar</h1>
    <label>Usuário<input name="username" autoComplete="username" required autoFocus /></label>
    <div className="login-password"><label htmlFor="login-password">Senha</label>
      <div><input id="login-password" type={visible ? 'text' : 'password'} name="password" autoComplete="current-password" required />
        <button type="button" aria-controls="login-password" onClick={() => setVisible(value => !value)}>
          {visible ? 'Ocultar senha' : 'Mostrar senha'}
        </button></div>
    </div>
    {error && <p role="alert">{error}</p>}
    <button className="primary" disabled={busy}>{busy ? 'Aguarde…' : 'Entrar'}</button>
  </form></main>
}
