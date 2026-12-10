import { useEffect, useState } from 'react'
import { accountRequest } from './accountApi'

export default function ClientHistory({ customerId, versionId, openVersion }) {
  const [rows, setRows] = useState([])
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
    {error && <p role="alert">{error}</p>}
    {!rows.length && !error && <p>Nenhum orçamento salvo para este cliente.</p>}
    {rows.map((r,i) => <div className="customer-directory" key={r.version_id || i}>
      <strong>{r.project}</strong>{r.work_code} {r.version_id && <>
        <button className="secondary" onClick={() => openVersion(r.version_id)}>Abrir orçamento {r.quotation_number} · v{r.version_number}</button>
        {r.created_at && <time dateTime={r.created_at}>{new Date(r.created_at).toLocaleString('pt-BR')}</time>}
        {r.total != null && <span>{Number(r.total).toLocaleString('pt-BR',{ style:'currency',currency:'BRL' })}</span>}
        {r.documents.map(doc => <button key={doc.id} onClick={() => download(doc,r.quotation_number)}>
          {doc.kind === 'orcamento' ? 'Baixar orçamento' : 'Baixar OP de conferência'}</button>)}</>}</div>)}
  </section>
}
