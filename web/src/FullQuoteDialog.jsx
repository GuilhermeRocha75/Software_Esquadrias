import { documentHeaders } from './accountApi'
import { useEffect, useRef, useState } from 'react'
import { calculateQuote } from './commercialQuote.js'
import { buildProductionLayoutRequest, selectedProfileColor } from './productionOrderRequest.js'
import CommercialQuote from './CommercialQuote.jsx'
import './full-quote.css'



function PdfActions({ payload, apiUrl, number, persistQuote }) {
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const active = useRef(null)
  useEffect(() => () => active.current?.abort(), [])
  useEffect(() => () => { if (result) URL.revokeObjectURL(result.url) }, [result])

  async function generate() {
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const saved = await persistQuote()
      const document = { ...JSON.parse(payload), number: saved.number, work_code: saved.workCode || '' }
      const response = await fetch(apiUrl + '/api/v1/quotes/full-pdf', {
        method: 'POST', signal: controller.signal, headers: { 'Content-Type': 'application/json', ...documentHeaders(saved.versionId) }, body: JSON.stringify(document),
      })
      if (!response.ok) {
        const detail = (await response.json().catch(() => ({}))).detail
        throw new Error(typeof detail === 'string' ? detail : 'Revise os dados do pedido e a conexão com a API.')
      }
      if (!response.headers.get('Content-Type')?.includes('application/pdf')) throw new Error('A API não retornou um PDF.')
      const blob = await response.blob()
      if (!controller.signal.aborted) setResult({ url: URL.createObjectURL(blob), missing: response.headers.get('X-Quote-Missing-Sketches') })
    } catch (err) {
      if (!controller.signal.aborted) setError(err.message)
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }
  return <div className="full-quote-pdf">
    <div className="op-file-actions">
      <button className="primary" onClick={generate} disabled={busy || !payload}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V10Zm0 0v7h7M8 15h8m-8 3h5" /></svg>
        {busy ? 'Gerando PDF…' : 'Gerar PDF do orçamento'}
      </button>
      {result && <>
        <a className="secondary" href={result.url} target="_blank" rel="noreferrer">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6Z" /><circle cx="12" cy="12" r="2.5" /></svg>
          Visualizar PDF
        </a>
        <a className="primary" href={result.url} download={'Orcamento-' + (number || 'completo').replace(/[^\w.-]/g, '-') + '.pdf'}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4" /></svg>
          Baixar PDF
        </a>
      </>}
    </div>
    {error && <p role="alert" className="op-error">{error}</p>}
    {result && <div className="op-result" role="status"><strong>PDF gerado</strong>
      {result.missing && <p>Croqui indisponível nos itens {result.missing}. A ausência está indicada no documento.</p>}
    </div>}
  </div>
}

const noteOptions = [
    'ESQUADRIAS EM PVC NA COR BRANCA COM 20 ANOS DE GARANTIA NO PERFIL!',
    'INCLUSO REMOÇÃO E DESCARTE DAS ESQUADRIAS EXISTENTES.',
    'INCLUSO SERVIÇOS DE GESSO NA CAIXA DE PERSIANA.',
    'NÃO INCLUSO SERVIÇO DE ALVENARIA, CASO NECESSÁRIO.',
    'ESQUADRIAS EM PVC NA COR PRETA COM 20 ANOS DE GARANTIA NO PERFIL!',
    'ESQUADRIAS EM PVC NA COR AMADEIRADA COM 20 ANOS DE GARANTIA NO PERFIL!',
]

export default function FullQuoteDialog({ isAdmin, backToItems, saving, quote, setQuote, items, data, apiUrl, close, money, modelLabel, persistQuote, companyId }) {
  const [saveMessage, setSaveMessage] = useState('')
  const dialog = useRef(null)
  useEffect(() => {
    const node = dialog.current
    node.showModal()
    return () => node.close()
  }, [])
  const result = calculateQuote(items, data?.items, quote.commercial)
  const options = quote.fullPdf || {}
  const update = (key, value) => setQuote(old => ({ ...old, fullPdf: { ...old.fullPdf, [key]: value } }))
  const selectedNotes = options.selectedNotes ?? quote.selectedNotes ?? []
  const colors = options.colors || {}
  let payload = null
  let message = ''
  if (!result) message = 'Recalcule o pedido para gerar o documento com os valores atuais.'
  else {
    try {
      const metadata = Object.fromEntries(items.map(item => [item.id, { finishKey: colors[item.id] || item.finish_key }]))
      const request = buildProductionLayoutRequest(items, quote, items.map(item => item.id), metadata, companyId)
      payload = JSON.stringify({
        include_findings: !!(isAdmin && options.includeFindings),
        company_id: companyId, client: quote.client, number: quote.number, city: quote.city, phone: quote.phone,
        email:quote.email || '', street_address:quote.streetAddress || '', uf:quote.uf || '',
        work_address:quote.workAddress || '', work_city:quote.workCity || '', work_uf:quote.workUf || '',
        technician:quote.technician || '', project: quote.project || '', client_code: quote.clientCode || '', work_code: quote.workCode || '',
        date: (quote.date || '').split('-').reverse().join('/'), notes: [...noteOptions.filter(note => selectedNotes.includes(note)), options.customNotesEnabled && options.customNotes?.trim()].filter(Boolean).join('\n'),
        payment: options.payment || '', delivery: options.delivery || '', validity: options.validity || '',
        installation: result.installation, lines: request.production_order.items.map((entry, i) => ({
          technical: entry.technical_input, label: request.context.item_labels[i].label, finish: entry.finish_key,
          unit: result.rows[i].unit, total: result.rows[i].total,
        })),
      })
    } catch (err) { message = err.message }
  }
  return <dialog ref={dialog} className="full-quote-dialog" aria-labelledby="quote-pdf-title" onCancel={close}
    >
    <div className="modal-head"><div><strong id="quote-pdf-title">Orçamento completo em PDF</strong>
      <span>{quote.client} · {quote.number}</span></div><button className="secondary" onClick={backToItems}>← Voltar para itens</button><button autoFocus onClick={close} aria-label="Fechar">×</button></div>
    <div className="full-quote-body">
      <CommercialQuote items={items} data={data} quote={quote} setQuote={setQuote} money={money} modelLabel={modelLabel} />
      <div className="form-grid">{[['payment', 'Condições de pagamento'], ['delivery', 'Prazo de entrega'], ['validity', 'Validade']].map(([key, label]) =>
        <label key={key}>{label}<input maxLength={500} value={options[key] || ''} onChange={e => update(key, e.target.value)} /></label>)}</div>
      <fieldset><legend>Observações do orçamento</legend>
        {isAdmin && <label><input type="checkbox" checked={!!options.includeFindings} onChange={e => update('includeFindings', e.target.checked)} /> Incluir página de pendências e divergências</label>}
        {noteOptions.map(note => <label key={note} style={{display: 'flex', gap: '0.5rem', marginBlock: '0.5rem'}}>
          <input type="checkbox" checked={selectedNotes.includes(note)} onChange={event =>
            update('selectedNotes', event.target.checked ? [...selectedNotes, note] : selectedNotes.filter(value => value !== note))} />
          {note}
        </label>)}
        <label><input type="checkbox" checked={!!options.customNotesEnabled} onChange={e => update('customNotesEnabled', e.target.checked)} /> Inserir observações personalizadas</label>
        {options.customNotesEnabled && <label>Texto da observação<textarea rows={3} maxLength={4000} value={options.customNotes || ''} onChange={e => update('customNotes', e.target.value)} /></label>}
      </fieldset>
      <div className="table-scroll"><table><thead><tr><th>Item</th><th>Medidas (mm)</th><th>Qtd.</th><th>Cor do croqui</th><th>Total</th></tr></thead>
        <tbody>{items.map((item, i) => <tr key={item.id}><td>{i + 1} · {item.family || 'CR'}</td><td>{item.width_mm} × {item.height_mm}</td><td>{item.quantity}</td>
          <td><select aria-label={'Cor do croqui do item ' + (i + 1)} value={selectedProfileColor(colors[item.id] || item.finish_key)}
            onChange={e => update('colors', { ...colors, [item.id]: e.target.value })}><option value="BRANCO">Branco</option><option value="PRETO">Preto</option></select></td>
          <td>{result ? money(result.rows[i].total) : '—'}</td></tr>)}</tbody></table></div>
      {result && <div className="summary-line"><span>Total com instalação</span><strong>{money(result.total)}</strong></div>}
      {message && <p role="status">{message}</p>}
      <button className="primary" disabled={saving} onClick={async () => {
        try { const result = await persistQuote(); setSaveMessage('Orçamento ' + result.number + ' salvo.') }
        catch (error) { setSaveMessage(error.message) }
      }}>Salvar orçamento</button><span role="status">{saveMessage}</span>
      <PdfActions persistQuote={persistQuote} key={payload || 'empty'} payload={payload} apiUrl={apiUrl} number={quote.number} />
    </div>
  </dialog>
}
