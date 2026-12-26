import { useState } from 'react'
import { Check, X } from 'lucide-react'
import { allergenLabel, allergens } from '../../services/foodOptions'

interface Props {
  value: string[]
  onChange: (value: string[]) => void
}

export default function AllergyPicker({ value, onChange }: Props) {
  const [other, setOther] = useState('')

  const custom = value.filter((item) => !allergens.some((a) => a.value === item))

  const toggle = (item: string) =>
    onChange(value.includes(item) ? value.filter((v) => v !== item) : [...value, item])

  function addOther() {
    const item = other.trim().toLowerCase()
    // "Peanuts" and "peanut" are the same choice.
    const known = allergens.find((a) => a.value === item || a.label.toLowerCase() === item)
    const next = known?.value ?? item
    if (next && !value.includes(next)) onChange([...value, next])
    setOther('')
  }

  return (
    <div className="allergy-picker">
      <div className="chips">
        {allergens.map((a) => (
          <button
            key={a.value}
            type="button"
            className="chip"
            aria-pressed={value.includes(a.value)}
            onClick={() => toggle(a.value)}
          >
            {value.includes(a.value) && <Check size={15} />}
            {a.label}
          </button>
        ))}
        {custom.map((item) => (
          <button
            key={item}
            type="button"
            className="chip"
            aria-pressed="true"
            aria-label={`Remove ${allergenLabel(item)}`}
            onClick={() => toggle(item)}
          >
            {allergenLabel(item)} <X size={15} />
          </button>
        ))}
      </div>
      <div className="add-row">
        <input
          className="input"
          value={other}
          aria-label="Another allergy"
          placeholder="Another allergy, e.g. mustard"
          onChange={(e) => setOther(e.target.value)}
          onKeyDown={(e) => {
            if (e.key !== 'Enter') return
            e.preventDefault()
            addOther()
          }}
        />
        <button type="button" className="button secondary" onClick={addOther} disabled={!other.trim()}>
          Add
        </button>
      </div>
    </div>
  )
}
