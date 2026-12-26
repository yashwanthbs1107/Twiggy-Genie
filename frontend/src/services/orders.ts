import { useEffect, useState } from 'react'
import queryClient from '../app/queryClient'
import type { Order } from '../types'
import { API_URL } from './api'
import { readEvents } from './events'
import { getToken } from './session'

export const orderSteps = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']

const labels: Record<string, string> = {
  PLACED: 'Order placed',
  ACCEPTED: 'Accepted by the restaurant',
  PREPARING: 'Being prepared',
  OUT_FOR_DELIVERY: 'On the way',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
}

export const orderLabel = (order: Order) => labels[order.status] ?? order.status

export const inProgress = (order: Order) => !['DELIVERED', 'CANCELLED'].includes(order.status)

/** An order that updates by itself: the server sends it whenever its status changes. */
export function useLiveOrder(id: string) {
  const [order, setOrder] = useState<Order>()

  useEffect(() => {
    const controller = new AbortController()
    let finished = false
    let retry: ReturnType<typeof setTimeout>

    async function follow() {
      try {
        const response = await fetch(`${API_URL}/orders/${id}/updates`, {
          headers: { Authorization: `Bearer ${getToken()}` },
          signal: controller.signal,
        })
        if (response.ok) {
          for await (const update of readEvents(response)) {
            setOrder(update)
            finished = !inProgress(update)
            void queryClient.invalidateQueries({ queryKey: ['orders'] })
          }
        }
      } catch {
        // The connection was lost, so it is opened again below.
      }
      if (!finished && !controller.signal.aborted) retry = setTimeout(follow, 5000)
    }

    void follow()

    return () => {
      controller.abort()
      clearTimeout(retry)
    }
  }, [id])

  return order
}
