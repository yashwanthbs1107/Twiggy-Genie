import { useState } from 'react'
import { queryOptions, useQuery } from '@tanstack/react-query'
import queryClient from '../app/queryClient'
import { useFeedback } from '../components/ui/feedback'
import type { Cart, Dish } from '../types'
import api, { apiErrorMessage } from './api'

const cartQuery = queryOptions({
  queryKey: ['cart'],
  queryFn: async () => (await api.get<Cart>('/cart')).data,
})

export const useCart = (enabled = true) => useQuery({ ...cartQuery, enabled })

export function useCartActions() {
  const { confirm, toast } = useFeedback()
  const [busy, setBusy] = useState(false)

  async function change(request: () => Promise<{ data: Cart } | null>) {
    setBusy(true)
    try {
      const response = await request()
      if (response) queryClient.setQueryData(cartQuery.queryKey, response.data)
    } catch (error) {
      toast(apiErrorMessage(error, "We couldn't update your cart. Please try again."), 'error')
    } finally {
      setBusy(false)
    }
  }

  const setQuantity = (dish: Dish, qty: number) => change(async () => {
    // Genie or another browser tab may have changed the cart since it was loaded.
    const cart = await queryClient.fetchQuery(cartQuery)
    const item = cart.items.find((i) => i.dish.id === dish.id)

    if (item) return api.patch<Cart>(`/cart/items/${item.cart_item_id}`, { qty })

    if (cart.items.length > 0 && cart.restaurant_id !== dish.restaurant_id) {
      const agreed = await confirm({
        title: 'Start a new cart?',
        message: `Your cart has food from ${cart.restaurant_name}. Adding this dish will remove it, because an order can only come from one restaurant.`,
        confirmLabel: 'Start new cart',
        cancelLabel: 'Keep my cart',
      })
      if (!agreed) return null
    }

    return api.post<Cart>('/cart/items', { dish_id: dish.id, qty })
  })

  const clear = () => change(async () => {
    const agreed = await confirm({
      title: 'Clear your cart?',
      message: 'This removes everything in it.',
      confirmLabel: 'Clear cart',
      danger: true,
    })
    return agreed ? api.delete<Cart>('/cart') : null
  })

  return { busy, setQuantity, clear }
}
