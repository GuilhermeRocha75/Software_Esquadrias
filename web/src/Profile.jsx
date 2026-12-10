import { useState, useEffect } from 'react'
import { accountRequest } from './accountApi'

export default function Profile({ member, close }) {
  const [message, setMessage] = useState('')
  const [people, setPeople] = useState([])
  const [busy, setBusy] = useState(false)
  const admin = ['ADMIN', 'OWNER'].includes(member.role)
  useEffect(() => {
    if (admin) accountRequest('/employees').then(setPeople).catch(e => setMessage(e.message))
  }, [admin])
  async function submit(event, employee) {
    event.preventDefault()
    const form = event.currentTarget
    const data = Object.fromEntries(new FormData(form))
    setBusy(true)
    try {
      if (employee) {
        if (!data.password) delete data.password
        const saved = await accountRequest(employee === true ? '/employees' : '/employees/' + employee.id, employee === true ? 'POST' : 'PUT', data)
        setPeople(await accountRequest('/employees'))
        setMessage((employee === true ? 'Funcionário cadastrado: ' : 'Usuário atualizado: ') + saved.username)
      } else {
        await accountRequest('/profile/password', 'PUT', data)
        setMessage('Senha alterada.')
      }
      if (!employee || employee === true) form.reset()
      else form.elements.password.value = ''
    } catch (e) { setMessage(e.message) } finally { setBusy(false) }
  }
  return <main className="content"><button className="secondary" onClick={close}>← Voltar ao início</button>
    <h1>Perfil do usuário</h1><p>{member.name} · {member.username} · {member.company}</p>
    <form className="card form-grid" onSubmit={e => submit(e, false)}>
      <label>Senha atual<input type="password" name="current" autoComplete="current-password" required /></label>
      <label>Nova senha<input type="password" name="password" autoComplete="new-password" minLength={4} required /></label>
      <button className="primary" disabled={busy}>Alterar senha</button></form>
    {admin && <><h2>Funcionários da empresa</h2><ul>{people.map(p => <li key={p.username}><form className="form-grid" onSubmit={e => submit(e,p)}>
        <label>Nome<input name="name" required maxLength={150} defaultValue={p.name}/></label>
        <label>Login (@{member.slug})<input name="login" required defaultValue={p.username.split('@')[0]}/></label>
        <label>Redefinir senha<input name="password" type="password" minLength={4} placeholder="Manter senha atual"/></label>
        <button disabled={busy}>Salvar alterações</button></form></li>)}</ul>
      <form className="card form-grid" onSubmit={e => submit(e, true)}>
        <label>Nome do funcionário<input name="name" required maxLength={150} /></label>
        <label>Login (@{member.slug})<input name="login" required maxLength={60} pattern="[a-z0-9][a-z0-9._\-]*" placeholder="amanda" /></label>
        <label>Senha inicial<input name="password" type="password" placeholder="Padrão da empresa" minLength={4} /></label>
        <button className="primary" disabled={busy}>Cadastrar funcionário</button></form></>}
    <p role="status">{message}</p></main>
}
