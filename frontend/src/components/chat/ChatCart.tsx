import { Link } from 'react-router-dom'
import { ShoppingBag } from 'lucide-react'
import { useCart, useCartActions } from '../../services/cart'
import { formatPrice, plural } from '../../services/format'
import QuantityButton from '../food/QuantityButton'
import VegMark from '../food/VegMark'

/** The cart next to the chat, which changes while Genie works on it. */
export function CartPanel({ active, locked }: { active: boolean; locked: boolean }) {
  const { data: cart } = useCart(active)
  const { busy, setQuantity } = useCartActions()

  return (
    <aside className="panel chat-cart" aria-label="Your cart">
      <h2>Your cart</h2>
      {!cart?.items.length ? (
        <p className="muted">Nothing here yet. Dishes show up as soon as Genie adds them.</p>
      ) : (
        <>
          <p className="muted">{cart.restaurant_name}</p>
          <ul>
            {cart.items.map((item) => (
              <li key={item.cart_item_id}>
                <VegMark type={item.dish.veg_type} />
                <span>{item.dish.name}</span>
                <strong>{formatPrice(item.line_total)}</strong>
                <QuantityButton
                  name={item.dish.name}
                  quantity={item.qty}
                  disabled={busy || locked}
                  onChange={(qty) => setQuantity(item.dish, qty)}
                />
              </li>
            ))}
          </ul>
          <p className="chat-cart-total"><span>Total</span><span>{formatPrice(cart.total)}</span></p>
          <Link to="/cart" className="button primary wide">Go to cart</Link>
        </>
      )}
    </aside>
  )
}

/** The same on small screens, where there is no room for a panel. */
export function CartBar({ active }: { active: boolean }) {
  const { data: cart } = useCart(active)
  if (!cart?.items.length) return null

  return (
    <Link to="/cart" className="cart-bar">
      <ShoppingBag size={18} />
      <span>{plural(cart.item_count, 'item')} from {cart.restaurant_name}</span>
      <strong>{formatPrice(cart.total)}</strong>
    </Link>
  )
}
