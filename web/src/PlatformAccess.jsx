import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi'
import './platform-access.css'

const request = (path, method, data) => accountRequest('/platform/' + path, method, data)
const blank = { name: '', login: '', password: '' }

function Register({ company, admin, save, busy }) {
  const [values,setValues] = useState(blank)
  const [error,setError] = useState('')
  const [focused,setFocused] = useState('')
  // Keep credential managers from filling administrative provisioning forms at mount.
  const credentialField = key => ({
    readOnly: focused !== key,
    onFocus: () => setFocused(key),
    onBlur: () => setFocused(''),
  })
  const prefix = company ? 'employee' : 'company'
  const field = key => ({
    name: prefix + '-' + key,
    value: values[key],
    onChange: event => { setValues({...values,[key]:event.target.value}); setError('') },
  })
  async function submit(event) {
    event.preventDefault()
    if (values.password.length < 4) {
      setError('Informe uma senha inicial com pelo menos quatro caracteres.')
      return
    }
    const raw = values.login.trim().toLowerCase()
    let login
    if (company) {
      const [local, domain, ...extra] = raw.split('@')
      if (!/^[a-z0-9][a-z0-9._-]{0,59}$/.test(local) || extra.length ||
          (domain !== undefined && domain !== company.slug)) {
        setError('Use o nome do funcionário ou o login completo com @' + company.slug + '.')
        return
      }
      login = local
    } else {
      login = raw.replace(/^adm@/, '')
      if (!/^[a-z0-9][a-z0-9-]{0,59}$/.test(login)) {
        setError('Exemplo: adm@Petra ou Petra. Use letras, números ou hífen no identificador.')
        return
      }
    }
    if (company && login + '@' + company.slug === admin.username.toLowerCase()) {
      setError('Informe um novo login de funcionário.')
      return
    }
    const path = company ? 'companies/'+company.id+'/employees' : 'companies'
    const payload = { name: values.name.trim(), password: values.password, [company ? 'login':'slug']:login }
    if (await save(path,'POST',payload, company ? 'Funcionário cadastrado.' : 'Empresa cadastrada.')) setValues(blank)
  }
  return <form autoComplete="off" onSubmit={submit} className="access-form">
    <label>{company ? 'Nome do funcionário' : 'Nome da empresa'}
      <input {...field('name')} autoComplete="off" required maxLength={150}/></label>
    <label>{company ? 'Login do funcionário' : 'Login do administrador'}
      <input {...field('login')} {...credentialField('login')} autoComplete="off" autoCapitalize="none" spellCheck={false} required
        placeholder={company ? 'nome@'+company.slug : 'adm@NomeEmpresa'}/></label>
    <label>Senha inicial<input {...field('password')} {...credentialField('password')} type="password" autoComplete={'section-'+prefix+' new-password'}
      required minLength={4} maxLength={256}/></label>
    {error && <p className="access-error" role="alert">{error}</p>}
    <div className="access-actions"><button className="access-primary" disabled={busy}>{company ? 'Cadastrar funcionário' : 'Cadastrar empresa'}</button></div>
  </form>
}

function EditCompany({company,save,busy,close}) {
  async function submit(event) {
    event.preventDefault()
    const data = Object.fromEntries(new FormData(event.currentTarget))
    if (await save('companies/'+company.id,'PATCH',data,'Dados da empresa atualizados.')) close()
  }
  return <form autoComplete="off" className="access-form access-edit" onSubmit={submit}>
    <label>Razão social<input name="legal_name" required maxLength={150} defaultValue={company.legal_name}/></label>
    <label>Nome fantasia<input name="trade_name" maxLength={150} defaultValue={company.trade_name || ''}/></label>
    <label>CPF / CNPJ<input name="document_number" maxLength={30} defaultValue={company.document_number || ''}/></label>
    <div className="access-actions"><button className="access-primary" disabled={busy}>Salvar alterações</button>
      <button type="button" disabled={busy} onClick={close}>Cancelar</button></div>
  </form>
}

export default function PlatformAccess({member}) {
  const [companies,setCompanies] = useState([])
  const [people,setPeople] = useState(null)
  const [selected,setSelected] = useState('')
  const [editing,setEditing] = useState(false)
  const [revision,refresh] = useState(0)
  const [busy,setBusy] = useState(false)
  const [message,setMessage] = useState('')
  const company = companies.find(row => row.id === selected)
  useEffect(() => {
    let current = true
    request('companies').then(rows => { if (current) setCompanies(rows) })
      .catch(e => { if (current) setMessage(e.message) })
    return () => { current = false }
  },[revision])
  useEffect(() => {
    let current = true
    if (selected) request('companies/'+selected+'/employees').then(rows => {
      if (current) setPeople({id:selected,rows})
    }).catch(e => { if (current) setMessage(e.message) })
    return () => { current = false }
  },[selected,revision])
  async function save(path,method,data,notice) {
    setBusy(true)
    try {
      await request(path,method,data)
      refresh(value => value + 1)
      setMessage(notice)
      return true
    } catch(e) { setMessage(e.message); return false }
    finally { setBusy(false) }
  }
  function select(id) { setSelected(id); setEditing(false); setMessage(''); setPeople(null) }
  return <section className="platform-access"><h2>Acessos da plataforma</h2>
    <section className="access-card"><h3>Cadastrar nova empresa</h3>
      <Register admin={member} save={save} busy={busy}/></section>
    <section className="access-card"><h3>Gerenciar empresa</h3>
      <label>Empresa<select disabled={busy} value={selected} onChange={e => select(e.target.value)}>
        <option value="">Selecione uma empresa</option>{companies.map(c =>
          <option key={c.id} value={c.id}>{c.legal_name} · {c.active ? 'Ativa':'Suspensa'}</option>)}</select></label>
      {company && <><div className="access-actions"><button disabled={busy} onClick={() => setEditing(true)}>Editar empresa</button>
        {company.id !== member.company_id && <button className={company.active ? 'access-suspend':''} disabled={busy} onClick={() =>
          save('companies/'+selected,'PUT',{active:!company.active},'Acesso da empresa atualizado.')}>{company.active ? 'Suspender empresa':'Reativar empresa'}</button>}</div>
        {editing && <EditCompany key={selected} company={company} save={save} busy={busy} close={() => setEditing(false)}/>}</>}
    </section>
    {company && <section className="access-card"><h3>Funcionários de {company.legal_name}</h3>
      {people?.id === selected && <ul>{people.rows.map(p => <li key={p.id}><div><strong>{p.name}</strong>
        <small>{p.username} · {p.active ? 'Ativo':'Suspenso'}</small></div>
        {p.platform_role !== 'PLATFORM_ADMIN' && <button disabled={busy} onClick={() =>
          save('employees/'+p.id,'PUT',{active:!p.active},'Acesso do funcionário atualizado.')}>{p.active ? 'Suspender acesso':'Reativar acesso'}</button>}</li>)}</ul>}
      <h4>Novo funcionário</h4><Register key={selected} company={company} admin={member} save={save} busy={busy}/>
    </section>}
    <p role="status" aria-live="polite">{message}</p>
  </section>
}
