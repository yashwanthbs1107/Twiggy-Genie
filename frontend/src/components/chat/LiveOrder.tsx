import { orderLabel, useLiveOrder } from '../../services/orders'
import OrderProgress from '../food/OrderProgress'

/** The progress of an order that was placed in this chat. */
export default function LiveOrder({ id }: { id: string }) {
  const order = useLiveOrder(id)
  if (!order) return null

  return (
    <div className="live-order">
      <div className="live-order-heading">
        <strong>{order.restaurant_name ?? 'Your order'}</strong>
        <span className={`status ${order.status.toLowerCase()}`} role="status">{orderLabel(order)}</span>
      </div>
      <OrderProgress order={order} />
    </div>
  )
}
