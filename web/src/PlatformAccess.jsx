import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi'

export default function PlatformAccess({ member }) {
  const [companies,setCompanies] = useState([])
  const [employees,setEmployees] = useState([])
  const [selected,setSelected] = useState('')
  const [revision,refresh] = useState(0)
  const [busy,setBusy] = useState(false)
  const [message,setMessage] = useState('')
  useEffect(() => {
    let current = true
    accountRequest('/platform/companies').then(rows => {
      if (current) setCompanies(rows)
    }).catch(e => { if (current) setMessage(e.message) })
    return () => { current = false }
  }, [revision])
  useEffect(() => {
    let current = true
    setEmployees([])
    if (selected) accountRequest('/platform/companies/' + selected + '/employees').then(rows => {
      if (current) setEmployees(rows)
    }).catch(e => { if (current) setMessage(e.message) })
    return () => { current = false }
  }, [selected,revision])
  async function save(path,method,data,form) {
    setBusy(true)
    try {
      await accountRequest('/platform/' + path,method,data)
      form?.reset()
      refresh(n => n + 1)
      setMessage('Acesso atualizado.')
    } catch (e) { setMessage(e.message) } finally { setBusy(false) }
  }
  function create(event,path) {
    event.preventDefault()
    const form = event.currentTarget
    save(path,'POST',Object.fromEntries(new FormData(form)),form)
  }
  const company = companies.find(c => c.id === selected)
  return <section><h2>Acessos da plataforma</h2>
    <form className="form-grid" onSubmit={e => create(e,'companies')}>
      <label>Nova empresa<input name="name" required maxLength={150}/></label>
      <label>Identificador para login<input name="slug" required pattern="[a-z0-9][a-z0-9\-]*" maxLength={60}/></label>
      <label>Senha inicial do administrador<input type="password" name="password" required minLength={4}/></label>
      <button disabled={busy}>Cadastrar empresa</button>
    </form>
    <label>Gerenciar empresa<select value={selected} onChange={e => setSelected(e.target.value)}>
      <option value="">Selecione</option>{companies.map(c =>
        <option key={c.id} value={c.id}>{c.legal_name} · {c.active ? 'Ativa':'Suspensa'}</option>)}
    </select></label>
    {company && <>{company.id !== member.company_id && <button disabled={busy} onClick={() =>
      save('companies/'+selected,'PUT',{active:!company.active})}>{company.active ? 'Suspender empresa':'Reativar empresa'}</button>}
      <h3>Funcionários de {company.legal_name}</h3>
      <ul>{employees.map(p => <li key={p.id}>{p.name} · {p.username} · {p.active ? 'Ativo':'Suspenso'}{' '}
        {p.platform_role !== 'PLATFORM_ADMIN' && <button disabled={busy} onClick={() =>
          save('employees/'+p.id,'PUT',{active:!p.active})}>{p.active ? 'Suspender acesso':'Reativar acesso'}</button>}</li>)}</ul>
      <form className="form-grid" onSubmit={e => create(e,'companies/'+selected+'/employees')}>
        <label>Nome<input required name="name"/></label><label>Login (@{company.slug})<input required name="login"/></label>
        <label>Senha inicial<input required minLength={4} type="password" name="password"/></label>
        <button disabled={busy}>Cadastrar funcionário</button></form></>}
    <p role="status">{message}</p></section>
}
