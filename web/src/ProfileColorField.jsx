import React from 'react'

const colors = ['BRANCO', 'PRETO', 'GOLDEN OAK', 'BRANCO INTERNO E PRETO EXTERNO', 'BRANCO INTERNO E GOLDEN OAK EXTERNO']

export default function ProfileColorField({ form, setForm }) {
  return <label>Cor dos perfis<select value={form.profileColor || form.finish_key || 'BRANCO'} onChange={event => {
    const color = event.target.value
    setForm(current => ({ ...current, profileColor: color, finish_key: color.includes('PRETO') ? 'PRETO' : 'BRANCO' }))
  }}>{colors.map(color => <option key={color}>{color}</option>)}</select></label>
}
