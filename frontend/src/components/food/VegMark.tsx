import type { Dish } from '../../types'

const labels = { veg: 'Vegetarian', egg: 'Contains egg', nonveg: 'Non-vegetarian' }

export default function VegMark({ type }: { type: Dish['veg_type'] }) {
  return <span className={`veg-mark ${type}`} role="img" aria-label={labels[type]} title={labels[type]} />
}
