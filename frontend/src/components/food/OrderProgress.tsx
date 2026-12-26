import { inProgress, orderSteps } from '../../services/orders'
import type { Order } from '../../types'

export default function OrderProgress({ order }: { order: Order }) {
  if (!inProgress(order)) return null
  const step = orderSteps.indexOf(order.status)

  return (
    <>
      <div className="progress" aria-hidden="true">
        {orderSteps.map((s, i) => <span key={s} className={i <= step ? 'done' : ''} />)}
      </div>
      <p className="muted">Delivery takes about {order.eta_minutes} min from when you ordered.</p>
    </>
  )
}
