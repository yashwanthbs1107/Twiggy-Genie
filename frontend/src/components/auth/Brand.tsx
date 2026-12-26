import { ChefHat } from 'lucide-react'
import { Link } from 'react-router-dom'

export default function Brand({ to = '/' }: { to?: string }) {
  return (
    <Link to={to} className="brand">
      <span className="brand-icon"><ChefHat size={20} /></span>
      Twiggy Genie
    </Link>
  )
}
