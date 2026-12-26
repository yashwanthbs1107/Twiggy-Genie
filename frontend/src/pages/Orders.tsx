import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ReceiptText } from 'lucide-react'
import queryClient from '../app/queryClient'
import OrderProgress from '../components/food/OrderProgress'
import type { TabProps } from '../components/layout/tabs'
import { useFeedback } from '../components/ui/feedback'
import PageMessage, { LoadError } from '../components/ui/PageMessage'
import api, { apiErrorMessage } from '../services/api'
import { formatPrice, formatTime } from '../services/format'
import { inProgress, orderLabel } from '../services/orders'
import type { Order } from '../types'

export default function Orders({ active }: TabProps) {
  const { confirm, toast } = useFeedback()
  const [cancelling, setCancelling] = useState('')
  const { data: orders, error, refetch } = useQuery({
    queryKey: ['orders'],
    queryFn: async () => (await api.get<{ orders: Order[] }>('/orders')).data.orders,
    enabled: active,
    // Follow an order while it's on its way.
    refetchInterval: (query) => (query.state.data?.some(inProgress) ? 20 * 1000 : false),
  })

  async function cancel(order: Order) {
    const agreed = await confirm({
      title: 'Cancel this order?',
      message: `Your ${formatPrice(order.total)} order from ${order.restaurant_name ?? 'the restaurant'} will be cancelled.`,
      confirmLabel: 'Cancel order',
      cancelLabel: 'Keep order',
      danger: true,
    })
    if (!agreed) return

    setCancelling(order.id)
    try {
      await api.post(`/orders/${order.id}/cancel`)
      toast('Your order is cancelled')
    } catch (e) {
      toast(apiErrorMessage(e, "We couldn't cancel that order. Please try again."), 'error')
    } finally {
      await queryClient.invalidateQueries({ queryKey: ['orders'] })
      setCancelling('')
    }
  }

  return (
    <div className="container page">
      <h1>Your orders</h1>

      {error && !orders ? (
        <LoadError error={error} what="your orders" retry={refetch} />
      ) : !orders ? (
        <div className="skeleton panel-skeleton" role="status" aria-label="Loading your orders" />
      ) : orders.length === 0 ? (
        <PageMessage
          icon={ReceiptText}
          title="No orders yet"
          action={<Link to="/home" className="button primary">Find something to eat</Link>}
        >
          Your orders and their progress will show up here.
        </PageMessage>
      ) : (
        <ul className="orders">
          {orders.map((order) => (
            <li key={order.id} className="panel order">
              <div className="panel-heading">
                <div>
                  <h2>{order.restaurant_name ?? 'Restaurant'}</h2>
                  <p className="muted">{formatTime(order.placed_at)}</p>
                </div>
                <span className={`status ${order.status.toLowerCase()}`}>{orderLabel(order)}</span>
              </div>

              <OrderProgress order={order} />

              <ul className="bill">
                {order.items.map((item) => (
                  <li key={item.dish_id}>
                    <span>{item.qty} × {item.name}</span>
                    <span>{formatPrice(item.price * item.qty)}</span>
                  </li>
                ))}
                <li className="bill-total"><span>Total</span><span>{formatPrice(order.total)}</span></li>
              </ul>

              {['PLACED', 'ACCEPTED'].includes(order.status) && (
                <button
                  type="button"
                  className="button secondary"
                  disabled={cancelling === order.id}
                  onClick={() => cancel(order)}
                >
                  {cancelling === order.id ? 'Cancelling...' : 'Cancel order'}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
