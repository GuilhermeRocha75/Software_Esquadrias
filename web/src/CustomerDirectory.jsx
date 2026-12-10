import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi'

export default function CustomerDirectory({ quote, setQuote, resetItems }) {
  const [rows, setRows] = useState([])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [query, setQuery] = useState('')
  const [term,setTerm] = useState('')
  const id = quote.customerId || ''
  useEffect(() => {
    let active = true
    accountRequest('/customers').then(list => active && setRows(list)).catch(e => active && setMessage(e.message))
    return () => { active = false }
  }, [])
  function select(row, reset = true) {
    if (reset) resetItems()
    setQuote(old => ({ ...old, ...(reset && { draftKey: crypto.randomUUID(), quotationId: null, version: 0, versionId: null, number: '', project: '', workCode: '', commercial: {}, fullPdf: {}, notes: '' }), customerId: row?.id || '', client: row?.name || '', city: row?.city || '',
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
  return <div className="customer-directory"><form onSubmit={e => { e.preventDefault(); setTerm(query.trim().toLowerCase()) }}><label>Buscar cliente<input type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Código, nome, CPF/CNPJ, cidade ou telefone" /></label><button className="secondary">Pesquisar</button></form><label>Carteira de clientes <select value={id} disabled={busy}
    onChange={event => select(rows.find(row => row.id === event.target.value), true)}>
    <option value="">Novo cliente</option>{rows.filter(row => row.id === id || [row.name,row.client_code,row.legacy_code,row.city,row.document_number,row.phone].some(v => String(v || '').toLowerCase().includes(term))).map(row => <option key={row.id} value={row.id}>{row.client_code} · {row.name}</option>)}</select></label>
    <button className="primary" disabled={busy || !quote.client.trim()} onClick={() => save()}>Salvar cliente</button>
    {id && <button className="secondary" disabled={busy} onClick={() => save(true)}>Excluir cliente</button>}
    <span role="status">{message}</span></div>
}
