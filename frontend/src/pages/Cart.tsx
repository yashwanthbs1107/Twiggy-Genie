import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ShoppingBag } from 'lucide-react'
import queryClient from '../app/queryClient'
import QuantityButton from '../components/food/QuantityButton'
import VegMark from '../components/food/VegMark'
import type { TabProps } from '../components/layout/tabs'
import { useFeedback } from '../components/ui/feedback'
import PageMessage, { LoadError } from '../components/ui/PageMessage'
import api, { apiErrorCode, apiErrorMessage } from '../services/api'
import { useCart, useCartActions } from '../services/cart'
import { formatPrice, plural } from '../services/format'
import { useUser } from '../services/user'

interface Preview {
  confirmation_id: string
  restaurant_name: string
  total: number
  eta_minutes: number
  items: { qty: number }[]
  requires_budget_confirmation: boolean
  already_ordered: boolean
}

export default function Cart({ active }: TabProps) {
  const navigate = useNavigate()
  const { confirm, toast } = useFeedback()
  const { data: cart, error, refetch } = useCart(active)
  const { data: user } = useUser(active)
  const { busy, setQuantity, clear } = useCartActions()
  const [placing, setPlacing] = useState(false)

  const deliverTo = [user?.address, user?.city].filter(Boolean).join(', ')

  async function placeOrder() {
    setPlacing(true)
    try {
      const { data: order } = await api.post<Preview>('/orders/preview')
      const dishes = order.items.reduce((sum, item) => sum + item.qty, 0)

      const agreed = await confirm({
        title: order.already_ordered ? 'Order this again?' : 'Place this order?',
        message: (
          <>
            {order.already_ordered && <p className="summary-note">You already have this same order on its way.</p>}
            <dl className="summary">
              <div><dt>From</dt><dd>{order.restaurant_name}</dd></div>
              <div><dt>Deliver to</dt><dd>{deliverTo}</dd></div>
              <div><dt>Items</dt><dd>{dishes}</dd></div>
              <div><dt>Arrives in</dt><dd>About {order.eta_minutes} min</dd></div>
              <div className="summary-total"><dt>Total</dt><dd>{formatPrice(order.total)}</dd></div>
            </dl>
          </>
        ),
        confirmLabel: order.already_ordered ? 'Order again' : 'Place order',
        cancelLabel: 'Not yet',
      })
      if (!agreed) return

      await api.post('/orders', {
        confirmation_id: order.confirmation_id,
        // The popup shows the total, so agreeing to it covers large orders too.
        confirm_large_order: order.requires_budget_confirmation,
      })
      toast('Your order is placed')
      navigate('/orders')
    } catch (e) {
      toast(
        apiErrorCode(e) === 'EXPIRED'
          ? 'That took a while, so the total needs a fresh look. Please place the order again.'
          : apiErrorMessage(e, "We couldn't place your order. Please try again."),
        'error',
      )
    } finally {
      setPlacing(false)
      void queryClient.invalidateQueries({ queryKey: ['cart'] })
    }
  }

  return (
    <div className="container page">
      <h1>Your cart</h1>

      {error && !cart ? (
        <LoadError error={error} what="your cart" retry={refetch} />
      ) : !cart ? (
        <div className="skeleton panel-skeleton" role="status" aria-label="Loading your cart" />
      ) : cart.items.length === 0 ? (
        <PageMessage
          icon={ShoppingBag}
          title="Your cart is empty"
          action={<Link to="/home" className="button primary">Find something to eat</Link>}
        >
          Add dishes from a restaurant's menu, or ask Genie to do it for you.
        </PageMessage>
      ) : (
        <div className="with-aside">
          <section className="panel" aria-label="Items in your cart">
            <div className="panel-heading">
              <h2><Link to={`/restaurant/${cart.restaurant_id}`}>{cart.restaurant_name}</Link></h2>
              <button type="button" className="link-button" onClick={clear} disabled={busy}>Clear cart</button>
            </div>
            <ul className="cart-items">
              {cart.items.map((item) => (
                <li key={item.cart_item_id}>
                  <VegMark type={item.dish.veg_type} />
                  <span className="cart-item-name">{item.dish.name}</span>
                  <QuantityButton
                    name={item.dish.name}
                    quantity={item.qty}
                    disabled={busy || placing}
                    onChange={(qty) => setQuantity(item.dish, qty)}
                  />
                  <span className="cart-item-price">{formatPrice(item.line_total)}</span>
                </li>
              ))}
            </ul>
            <Link to={`/restaurant/${cart.restaurant_id}`} className="text-link">Add more dishes</Link>
          </section>

          <aside className="panel cart-aside" aria-label="Order summary">
            <h2>Order summary</h2>
            <p className="muted">Deliver to</p>
            <p>
              {deliverTo || 'No address yet'}{' '}
              <Link to="/profile" className="text-link">{user?.address ? 'Change' : 'Add address'}</Link>
            </p>
            <ul className="bill">
              <li className="bill-total">
                <span>Total for {plural(cart.item_count, 'item')}</span>
                <span>{formatPrice(cart.total)}</span>
              </li>
            </ul>
            <button type="button" className="button primary wide" onClick={placeOrder} disabled={busy || placing}>
              {placing ? 'One moment...' : 'Place order'}
            </button>
          </aside>
        </div>
      )}
    </div>
  )
}
