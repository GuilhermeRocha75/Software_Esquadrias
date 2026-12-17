import PlatformAccess from './PlatformAccess'
import { useEffect, useState } from 'react'
import Profile from './Profile'
import { accountRequest } from './accountApi'

const fields = {factor:'Fator de margem geral', perArea:'Instalação (R$/m²)', perUnit:'Instalação (R$/unidade)', fixed:'Frete (R$)'}

function Company({ onSave }) {
  const [config, setConfig] = useState(null)
  const [catalog, setCatalog] = useState({})
  const [query, setQuery] = useState('')
  const [code, setCode] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    Promise.all([accountRequest('/company/configuration'), accountRequest('/company/catalog')])
      .then(([value, list]) => { setConfig(value); setCatalog(list) }).catch(e => setMessage(e.message))
  }, [])
  const change = (key,value) => setConfig(old => ({...old,[key]:value}))
  const items = {...catalog,...config?.materials}
  const selected = items[code]
  function editItem(key,value) {
    change('materials',{...config.materials,[code]:{price:selected?.price ?? 0, description:selected?.description || code,
      supplier:selected?.supplier || '',[key]:value}})
  }
  async function upload(file) {
    if (!file) return
    if (file.size > 3 * 1024 * 1024) { setMessage('Selecione uma imagem de até 3 MB.'); return }
    setBusy(true)
    const reader = new FileReader()
    reader.onload = () => { change('cover', reader.result.split(',')[1]); setBusy(false); setMessage('Capa selecionada. Salve para aplicar.') }
    reader.onerror = () => { setBusy(false); setMessage('Falha ao ler a imagem.') }
    reader.readAsDataURL(file)
  }
  async function save(e) {
    e.preventDefault()
    setBusy(true)
    try {
      const saved = await accountRequest('/company/configuration','PUT',config)
      setConfig(saved); onSave(saved); setMessage('Configurações da empresa salvas.')
    } catch (error) { setMessage(error.message) } finally { setBusy(false) }
  }
  return <><p role="status">{message}</p>{config && <form className="company-form" onSubmit={save}><fieldset disabled={busy}>
    <legend>Valores padrão do orçamento</legend><div className="form-grid">
    {Object.entries(fields).map(([key,label]) => <label key={key}>{label}<input required type="number" step="any"
      min={key === 'factor' ? 0.000001 : 0} value={config[key]} onChange={e => change(key,e.target.value)}/></label>)}</div>
    </fieldset><fieldset disabled={busy}><legend>Materiais e fornecedores</legend><div className="form-grid">
    <label>Buscar material<input value={query} onChange={e => setQuery(e.target.value)} placeholder="Código ou descrição"/></label>
    <label>Item<select value={code} onChange={e => setCode(e.target.value)}><option value="">Selecione</option>
    {Object.entries(items).filter(([k,v]) => k === code || (k+' '+v.description).toLowerCase().includes(query.toLowerCase())).map(([k,v]) =>
      <option key={k} value={k}>{k} · {v.description}</option>)}</select></label>
    {query.trim() && !items[query.trim()] && <button type="button" onClick={() => {
      const key = query.trim(); change('materials',{...config.materials,[key]:{description:key,price:0,supplier:''}}); setCode(key)
    }}>Cadastrar código {query.trim()}</button>}
    {selected && <><label>Descrição<input required value={selected.description} onChange={e => editItem('description',e.target.value)}/></label>
    <label>Fornecedor<input value={selected.supplier || ''} onChange={e => editItem('supplier',e.target.value)}/></label>
    <label>Custo por {catalog[code]?.unit || 'unidade do material'} (R$)<input required type="number" min="0" step="any" value={selected.price} onChange={e => editItem('price',e.target.value)}/></label></>}
    </div></fieldset><fieldset disabled={busy}><legend>Capa do orçamento</legend><label>Imagem de apresentação (até 3 MB)<input type="file" accept="image/jpeg,image/png,image/webp" onChange={e => upload(e.target.files[0])}/></label>
    {config.cover && <><img alt="Capa selecionada" style={{display:'block',maxHeight:180,maxWidth:'100%'}} src={'data:image/'+(config.cover.startsWith('/9j/')?'jpeg':config.cover.startsWith('UklG')?'webp':'png')+';base64,'+config.cover}/>
    <button type="button" onClick={() => change('cover','')}>Remover capa personalizada</button></>}
    </fieldset><div className="section-footer"><button disabled={busy} className="primary">Salvar configurações</button></div>
    </form>}</>
}

export default function Settings({member,close,onSave}) {
  const [tab,setTab] = useState('Perfil')
  const tabs = ['Perfil']
  if (['ADMIN','OWNER'].includes(member.role)) tabs.push('Empresa')
  if (member.platform_role === 'PLATFORM_ADMIN') tabs.push('Acessos')
  return <main className="content"><button className="secondary" onClick={close}>← Voltar ao início</button>
    <h1>Configurações</h1><div className="settings-layout"><nav aria-label="Configurações">{tabs.map(name =>
      <button key={name} className={tab === name ? 'primary':'secondary'} aria-pressed={tab === name} onClick={() => setTab(name)}>{name}</button>)}</nav>
    <div className="settings-panel">{tab === 'Perfil' ? <Profile member={member}/> : tab === 'Acessos' ? <PlatformAccess member={member}/> : <Company onSave={onSave}/>}</div></div></main>
}
