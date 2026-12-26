import { Minus, Plus } from 'lucide-react'

interface Props {
  name: string
  quantity: number
  disabled: boolean
  onChange: (quantity: number) => void
}

export default function QuantityButton({ name, quantity, disabled, onChange }: Props) {
  if (quantity === 0) {
    return (
      <button
        type="button"
        className="add-button"
        disabled={disabled}
        onClick={() => onChange(1)}
        aria-label={`Add ${name}`}
      >
        Add
      </button>
    )
  }

  return (
    <div className="stepper" role="group" aria-label={`Quantity of ${name}`}>
      <button type="button" disabled={disabled} onClick={() => onChange(quantity - 1)} aria-label={`One less ${name}`}>
        <Minus size={15} />
      </button>
      <span aria-live="polite">{quantity}</span>
      <button
        type="button"
        disabled={disabled || quantity >= 50}
        onClick={() => onChange(quantity + 1)}
        aria-label={`One more ${name}`}
      >
        <Plus size={15} />
      </button>
    </div>
  )
}
