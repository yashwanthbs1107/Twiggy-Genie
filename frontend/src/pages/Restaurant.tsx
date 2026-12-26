import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Clock, Flame, Search, SearchX, Store } from 'lucide-react'
import QuantityButton from '../components/food/QuantityButton'
import Rating from '../components/food/Rating'
import VegMark from '../components/food/VegMark'
import PageMessage, { LoadError } from '../components/ui/PageMessage'
import { useCart, useCartActions } from '../services/cart'
import api, { apiErrorCode } from '../services/api'
import { cuisinePhoto } from '../services/foodImages'
import { allergenLabel } from '../services/foodOptions'
import { formatPrice, plural } from '../services/format'
import type { Dish, Restaurant as RestaurantInfo } from '../types'

interface Menu {
  restaurant: RestaurantInfo
  dishes: Dish[]
  excluded_count: number
}

export default function Restaurant({ id }: { id: string }) {
  const menu = useQuery({
    queryKey: ['menu', id],
    queryFn: async () => {
      try {
        return (await api.get<Menu>(`/restaurants/${id}/menu`)).data
      } catch (error) {
        if (apiErrorCode(error) === 'not_found') return null
        throw error
      }
    },
    staleTime: 60 * 1000,
  })
  const { data: cart } = useCart()
  const { busy, setQuantity } = useCartActions()
  const [text, setText] = useState('')
  const [vegOnly, setVegOnly] = useState(false)

  const name = menu.data?.restaurant.name
  useEffect(() => { document.title = `${name ?? 'Restaurant'} | Twiggy Genie` }, [name])

  const back = <Link to="/home" className="back-link"><ArrowLeft size={18} /> All restaurants</Link>

  if (menu.error && !menu.data) {
    return <div className="container page">{back}<LoadError error={menu.error} what="this menu" retry={menu.refetch} /></div>
  }

  if (menu.data === undefined) {
    return (
      <div className="container page" role="status" aria-label="Loading the menu">
        {back}
        <div className="skeleton cover-skeleton" />
        <div className="skeleton line-skeleton" />
      </div>
    )
  }

  if (menu.data === null) {
    return (
      <div className="container page">
        <PageMessage
          icon={Store}
          title="We couldn't find that restaurant"
          action={<Link to="/home" className="button primary">See all restaurants</Link>}
        />
      </div>
    )
  }

  const { restaurant, dishes, excluded_count: hidden } = menu.data
  const words = text.trim().toLowerCase()
  const shown = dishes.filter(
    (dish) => dish.name.toLowerCase().includes(words) && (!vegOnly || dish.veg_type === 'veg'),
  )
  const quantity = (dish: Dish) => cart?.items.find((i) => i.dish.id === dish.id)?.qty ?? 0
  const mixed = dishes.some((d) => d.veg_type !== 'veg') && dishes.some((d) => d.veg_type === 'veg')

  return (
    <div className="container page">
      {back}
      <img
        src={cuisinePhoto(restaurant.cuisine, restaurant.id)}
        alt=""
        className="cover"
        width={800}
        height={540}
      />

      <div className="restaurant-heading">
        <div>
          <h1>{restaurant.name}</h1>
          <p>{restaurant.cuisine} · {restaurant.city} · <span aria-label={`Price level ${restaurant.price_band} of 3`}>{'₹'.repeat(restaurant.price_band)}</span></p>
          <p className="restaurant-facts">
            <Clock size={16} /> {restaurant.eta_minutes} min delivery
            <span className={restaurant.is_open ? 'open' : 'closed'}>
              {restaurant.is_open ? 'Open' : 'Closed right now'}
            </span>
            {restaurant.open_hours.replace('-', ' to ')}
          </p>
        </div>
        <Rating value={restaurant.rating} />
      </div>

      <div className="with-aside">
        <section aria-labelledby="menu-title">
          <div className="menu-tools">
            <h2 id="menu-title">Menu</h2>
            {mixed && (
              <button type="button" className="chip" aria-pressed={vegOnly} onClick={() => setVegOnly(!vegOnly)}>
                <VegMark type="veg" /> Veg only
              </button>
            )}
            <label className="input-wrap menu-search">
              <Search size={18} />
              <input
                type="search"
                value={text}
                aria-label="Search this menu"
                placeholder="Search this menu"
                onChange={(e) => setText(e.target.value)}
              />
            </label>
          </div>

          {hidden > 0 && (
            <p className="note">
              {plural(hidden, 'dish').replace('dishs', 'dishes')} left out because of your diet or
              allergies. <Link to="/profile" className="text-link">Change preferences</Link>
            </p>
          )}

          {shown.length === 0 ? (
            <PageMessage icon={SearchX} title={dishes.length ? 'No dish matches that' : 'Nothing here fits your preferences'} />
          ) : (
            <ul className="dishes">
              {shown.map((dish) => (
                <li key={dish.id} className="dish">
                  <div>
                    <VegMark type={dish.veg_type} />
                    <h3>{dish.name}</h3>
                    <p className="dish-price">{formatPrice(dish.price)} <Rating value={dish.rating} /></p>
                    <p className="dish-details">
                      {dish.spice_level >= 4 && <span className="spicy"><Flame size={14} /> Spicy</span>}
                      {dish.allergens.length > 0
                        ? `Contains ${dish.allergens.map((a) => allergenLabel(a).toLowerCase()).join(', ')}`
                        : 'No listed allergens'}
                    </p>
                  </div>
                  <QuantityButton
                    name={dish.name}
                    quantity={quantity(dish)}
                    disabled={busy || !restaurant.is_open}
                    onChange={(qty) => setQuantity(dish, qty)}
                  />
                </li>
              ))}
            </ul>
          )}
        </section>

        <aside className="panel cart-aside" aria-label="Your cart">
          <h2>Your cart</h2>
          {cart?.items.length ? (
            <>
              <p className="muted">{cart.restaurant_name}</p>
              <ul className="bill">
                {cart.items.map((item) => (
                  <li key={item.cart_item_id}>
                    <span>{item.qty} × {item.dish.name}</span>
                    <span>{formatPrice(item.line_total)}</span>
                  </li>
                ))}
                <li className="bill-total"><span>Total</span><span>{formatPrice(cart.total)}</span></li>
              </ul>
              <Link to="/cart" className="button primary wide">Go to cart</Link>
            </>
          ) : (
            <p className="muted">Dishes you add will show up here.</p>
          )}
        </aside>
      </div>
    </div>
  )
}
