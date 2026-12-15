import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi'

export default function ClientHistory({ customerId, versionId, openVersion }) {
  const [rows, setRows] = useState([])
  const [date, setDate] = useState('')
  const visible = rows.filter(row => !date || new Date(row.created_at).toLocaleDateString('sv-SE') === date)
  async function remove(row) {
    if (!window.confirm('Excluir o orçamento ' + row.quotation_number + ' e todas as suas versões do histórico?')) return
    try {
      await accountRequest('/quotations/' + row.quotation_id, 'DELETE')
      setRows(list => list.filter(item => item.quotation_id !== row.quotation_id))
    } catch (e) { setError(e.message) }
  }
  const [error, setError] = useState('')
  useEffect(() => {
    let active = true
    setRows([])
    setError('')
    accountRequest('/customers/' + customerId + '/history').then(value => active && setRows(value))
      .catch(e => active && setError(e.message))
    return () => { active = false }
  }, [customerId, versionId])
  async function download(doc, number) {
    try {
      const blob = await accountRequest('/documents/' + doc.id)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = doc.kind + '-' + number + '.pdf'
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 10000)
    } catch (e) { setError(e.message) }
  }
  return <section className="card"><h2>Histórico do cliente</h2>
    <label>Data de salvamento <input type="date" value={date} onChange={e => setDate(e.target.value)} /></label>
    {date && <button onClick={() => setDate('')}>Limpar filtro</button>}
    {date && rows.length > 0 && !visible.length && <p>Nenhum orçamento salvo nesta data.</p>}
    {error && <p role="alert">{error}</p>}
    {!rows.length && !error && <p>Nenhum orçamento salvo para este cliente.</p>}
    {visible.map((r,i) => <div className="customer-directory" key={r.version_id || i}>
      <strong>{r.project}</strong>{r.work_code} {r.version_id && <>
        <button className="secondary" onClick={() => openVersion(r.version_id)}>Abrir orçamento {r.quotation_number} · v{r.version_number}</button>
        <button className="secondary" onClick={() => remove(r)}>Excluir orçamento</button>
        {r.created_at && <time dateTime={r.created_at}>{new Date(r.created_at).toLocaleString('pt-BR')}</time>}
        {r.total != null && <span>{Number(r.total).toLocaleString('pt-BR',{ style:'currency',currency:'BRL' })}</span>}
        {r.documents.map(doc => <button key={doc.id} onClick={() => download(doc,r.quotation_number)}>
          {doc.kind === 'orcamento' ? 'Baixar orçamento' : 'Baixar OP de conferência'}</button>)}</>}</div>)}
  </section>
}
