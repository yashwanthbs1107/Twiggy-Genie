import { Star } from 'lucide-react'

export default function Rating({ value }: { value: number }) {
  return (
    <span className="rating" aria-label={`Rated ${value} out of 5`}>
      {value.toFixed(1)} <Star size={11} fill="currentColor" strokeWidth={0} />
    </span>
  )
}
