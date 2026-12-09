import React from 'react'

export const colors = ['BRANCO', 'PRETO', 'GOLDEN OAK', 'BRANCO INTERNO E PRETO EXTERNO', 'BRANCO INTERNO E GOLDEN OAK EXTERNO']

export function withProfileColor(item, color) {
  return { ...item, profileColor: color, finish_key: color.includes('PRETO') ? 'PRETO' : 'BRANCO' }
}

export default function ProfileColorField({ form, setForm }) {
  return <label>Cor dos perfis<select value={form.profileColor || form.finish_key || 'BRANCO'} onChange={event => {
    const color = event.target.value
    setForm(current => withProfileColor(current, color))
  }}>{colors.map(color => <option key={color}>{color}</option>)}</select></label>
}
