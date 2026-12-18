import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi'

export default function ClientHistory({ customerId, versionId, openVersion }) {
  const [rows, setRows] = useState([])
  const [loading,setLoading] = useState(true)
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
    setLoading(true)
    setRows([])
    setError('')
    accountRequest('/customers/' + customerId + '/history').then(value => active && setRows(value))
      .catch(e => active && setError(e.message))
      .finally(() => active && setLoading(false))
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
  return <section className="card client-history" aria-label="Histórico de orçamentos">
    <header><h2>Histórico de orçamentos</h2><div className="history-filter">
      <label>Data de salvamento<input type="date" value={date} onChange={e => setDate(e.target.value)}/></label>
      {date && <button className="secondary" onClick={() => setDate('')}>Limpar filtro</button>}
    </div></header>
    {error && <p role="alert">{error}</p>}
    {loading && <p role="status">Carregando histórico…</p>}
    {!loading && !error && !visible.length && <p>{date ? 'Nenhum orçamento salvo nesta data.' : 'Nenhum orçamento salvo para este cliente.'}</p>}
    {visible.map(r => <article key={r.version_id || r.quotation_id} className="history-record">
      <div className="history-line"><strong>Orçamento {r.quotation_number} · v{r.version_number}</strong>
        {r.total != null && <strong>{Number(r.total).toLocaleString('pt-BR',{style:'currency',currency:'BRL'})}</strong>}</div>
      <div className="history-line"><span>{[r.project,r.work_code].filter(Boolean).join(' · ') || 'Sem obra informada'}</span>
        {r.created_at && <time dateTime={r.created_at}>{new Date(r.created_at).toLocaleString('pt-BR')}</time>}</div>
      <div className="history-actions">
        <button className="primary" onClick={() => openVersion(r.version_id)}>Abrir orçamento {r.quotation_number} · v{r.version_number}</button>
        {r.documents.map(doc => <button key={doc.id} className="secondary" onClick={() => download(doc,r.quotation_number)}>
          {doc.kind === 'orcamento' ? 'Baixar orçamento' : 'Baixar OP de conferência'}</button>)}
        <button className="secondary history-delete" onClick={() => remove(r)}>Excluir orçamento</button>
      </div>
    </article>)}
  </section>
}
