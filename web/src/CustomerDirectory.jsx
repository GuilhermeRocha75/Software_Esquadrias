import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi'

export default function CustomerDirectory({ quote, setQuote, resetItems, children, onContinue }) {
  const [rows, setRows] = useState([])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [query, setQuery] = useState('')
  const [expanded, setExpanded] = useState(false)
  const normalize = value => String(value ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()
  const term = normalize(query)
  const digits = term.replace(/\D/g,'')
  const matches = term ? rows.filter(row =>
    [row.name,row.client_code,row.legacy_code,row.city,row.document_number,row.phone].some(v => normalize(v).includes(term)) ||
    (digits && /^[\d\s()./+\-]+$/.test(term) && [row.phone,row.document_number].some(v => String(v || '').replace(/\D/g,'').includes(digits)))) : rows
  const id = quote.customerId || ''
  useEffect(() => {
    let active = true
    accountRequest('/customers').then(list => active && setRows(list)).catch(e => active && setMessage(e.message))
    return () => { active = false }
  }, [])
  function select(row, reset = true) {
    setExpanded(false)
    setQuery('')
    setMessage('')
    if (reset) resetItems()
    setQuote(old => ({ ...old, ...(reset && { date: new Date().toLocaleDateString('sv-SE'), draftKey: crypto.randomUUID(), quotationId: null, version: 0, versionId: null, number: '', project: '', workCode: '', commercial: {}, fullPdf: {}, notes: '' }), customerId: row?.id || '', client: row?.name || '', city: row?.city || '',
      phone: row?.phone || '', clientCode: row?.client_code || '', documentNumber: row?.document_number || '' }))
  }
  async function save(remove = false) {
    if (remove && !window.confirm('Excluir este cliente da carteira?')) return
    setMessage('')
    setBusy(true)
    try {
      const path = id ? '/customers/' + id : '/customers'
      if (remove) {
        await accountRequest(path, 'DELETE')
        setRows(list => list.filter(row => row.id !== id))
        select(null)
      } else {
        const saved = await accountRequest(path, id ? 'PUT' : 'POST', { name: quote.client, phone: quote.phone,
          city: quote.city, client_code: quote.clientCode || '', document_number: quote.documentNumber || '' })
        setRows(list => [...list.filter(row => row.id !== saved.id), saved].sort((a,b) => a.name.localeCompare(b.name)))
        select(saved, false)
      }
      setMessage(remove ? 'Cliente excluído.' : 'Cliente salvo na carteira da empresa.')
    } catch (e) { setMessage(e.message) } finally { setBusy(false) }
  }
  function choose(row) {
    if (row) select(row, row.id !== id)
  }
  return <>
    <form className="customer-search" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setExpanded(false) }} onKeyDown={e => { if (e.key === 'Escape') setExpanded(false) }} onSubmit={event => {
      event.preventDefault()
      if (expanded && matches.length === 1) choose(matches[0])
    }}>
      <label>Buscar cliente<input type="search" disabled={busy} value={query} onFocus={() => setExpanded(true)} onClick={() => setExpanded(true)} onChange={e => { setQuery(e.target.value); setExpanded(true) }}
        placeholder="Nome, código, CPF/CNPJ, cidade ou telefone" /></label>
      {expanded && <ul>{matches.map(row => <li key={row.id}><button type="button" disabled={busy} onClick={() => choose(row)}>
        {row.client_code} · {row.name} {row.city && '· ' + row.city}</button></li>)}</ul>}
      {expanded && !matches.length && <span>Nenhum cliente encontrado.</span>}
    </form>
    {children}
    <div className="section-footer">
      <button className="secondary" disabled={busy} onClick={() => select(null)}>Novo Cliente</button>
      <button className="primary" disabled={busy || !quote.client.trim()} onClick={() => save()}>Salvar cliente</button>
      {id && <button className="secondary" disabled={busy} onClick={() => save(true)}>Excluir cliente</button>}
      <button className="primary" disabled={busy} onClick={onContinue}>Continuar para itens →</button>
    </div>
    <span role="status">{message}</span>
  </>
}
