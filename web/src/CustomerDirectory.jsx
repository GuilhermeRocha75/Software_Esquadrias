import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi'

export default function CustomerDirectory({ quote, setQuote }) {
  const [rows, setRows] = useState([])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const id = quote.customerId || ''
  useEffect(() => {
    let active = true
    accountRequest('/customers').then(list => active && setRows(list)).catch(e => active && setMessage(e.message))
    return () => { active = false }
  }, [])
  function select(row) {
    setQuote(old => ({ ...old, customerId: row?.id || '', client: row?.name || '', city: row?.city || '',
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
        select(saved)
      }
      setMessage(remove ? 'Cliente excluído.' : 'Cliente salvo na carteira da empresa.')
    } catch (e) { setMessage(e.message) } finally { setBusy(false) }
  }
  return <div className="customer-directory"><label>Carteira de clientes <select value={id} disabled={busy}
    onChange={event => select(rows.find(row => row.id === event.target.value))}>
    <option value="">Novo cliente</option>{rows.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
    <button className="primary" disabled={busy || !quote.client.trim()} onClick={() => save()}>Salvar cliente</button>
    {id && <button className="secondary" disabled={busy} onClick={() => save(true)}>Excluir cliente</button>}
    <span role="status">{message}</span></div>
}
