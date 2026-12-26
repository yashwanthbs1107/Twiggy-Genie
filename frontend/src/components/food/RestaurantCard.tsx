import { Link } from 'react-router-dom'
import { Clock } from 'lucide-react'
import { cuisinePhoto } from '../../services/foodImages'
import type { Restaurant } from '../../types'
import Rating from './Rating'

export default function RestaurantCard({ restaurant }: { restaurant: Restaurant }) {
  const dishes = [...new Set(
    (restaurant.sample_dishes ?? []).map((dish) => dish.name.replace(/ \(.*\)$/, '')),
  )]

  return (
    <Link to={`/restaurant/${restaurant.id}`} className="restaurant-card">
      <div className="restaurant-photo">
        <img src={cuisinePhoto(restaurant.cuisine, restaurant.id)} alt="" loading="lazy" width={800} height={540} />
        <span className="eta"><Clock size={13} /> {restaurant.eta_minutes} min</span>
      </div>
      <div className="restaurant-title">
        <h3>{restaurant.name}</h3>
        <Rating value={restaurant.rating} />
      </div>
      <p className="restaurant-meta">
        <span>{restaurant.cuisine}</span>
        <span aria-label={`Price level ${restaurant.price_band} of 3`}>{'₹'.repeat(restaurant.price_band)}</span>
      </p>
      {dishes.length > 0 && <p className="restaurant-dishes">{dishes.join(', ')}</p>}
    </Link>
  )
}
